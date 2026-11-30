# -*- coding: utf-8 -*-
"""
Практическая работа №23. Разработка простейшего приложения с использованием PyQt5.

Приложение «Калькулятор стоимости заказа»:
    * интерфейс собран в Qt Designer (файл ui/main_window.ui);
    * модуль интерфейса сгенерирован командой
      pyuic5 ui/main_window.ui -o generated/ui_main_window.py;
    * диалоговое окно «О программе» собрано в ui/about_dialog.ui;
    * все ошибки ввода перехватываются и выводятся в диалоговых окнах,
      приложение не закрывается.

Запуск:  python app_cost_calculator.py
"""

import functools
import logging
import sys
import traceback
from datetime import datetime

from PyQt5 import QtCore, QtWidgets

from generated.ui_about_dialog import Ui_AboutDialog
from generated.ui_main_window import Ui_MainWindow

# ---------------------------------------------------------------------------
# Константы предметной области
# ---------------------------------------------------------------------------
CURRENCY_RATES = {          # сколько рублей стоит одна единица валюты
    "RUB": 1.00,
    "USD": 92.50,
    "EUR": 99.80,
    "CNY": 12.80,
}
DELIVERY_PRICE = 450.0      # фиксированная стоимость доставки, руб.
INSURANCE_RATE = 0.02       # страхование заказа, доля от суммы
CLIENT_DISCOUNTS = {        # базовая скидка по типу клиента
    "retail": 0.0,
    "wholesale": 0.05,
    "partner": 0.10,
}
MAX_TOTAL_DISCOUNT = 0.45   # защита от «отрицательного» итога

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"


def format_money(value: float) -> str:
    """Форматирует число как 1 234 567.89 (пробел — разделитель разрядов)."""
    return f"{value:,.2f}".replace(",", " ")


def safe_slot(func):
    """Декоратор: любое исключение в обработчике превращается в диалог,
    приложение продолжает работу и не завершается аварийно."""

    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        try:
            return func(self, *args, **kwargs)
        except ValidationError as error:
            QtWidgets.QMessageBox.warning(
                self,
                "Некорректные данные",
                "Расчёт невозможен. Проверьте введённые данные.\n\n" + str(error),
            )
            self.statusBar().showMessage("Проверьте введённые данные", 4000)
        except Exception as error:                      # noqa: BLE001
            logging.error("Необработанная ошибка:\n%s", traceback.format_exc())
            QtWidgets.QMessageBox.critical(
                self,
                "Ошибка",
                "Во время выполнения операции произошла ошибка:\n\n"
                f"{type(error).__name__}: {error}\n\n"
                "Приложение продолжает работу.",
            )
        return None

    return wrapper


class ValidationError(ValueError):
    """Ошибка проверки данных, введённых пользователем."""


# ---------------------------------------------------------------------------
# Диалоговое окно «О программе» (интерфейс из about_dialog.ui)
# ---------------------------------------------------------------------------
class AboutDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_AboutDialog()
        self.ui.setupUi(self)
        self.resize(470, 340)
        self.ui.okButton.clicked.connect(self.accept)


# ---------------------------------------------------------------------------
# Главное окно приложения
# ---------------------------------------------------------------------------
class CalculatorWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

        self.ui.totalLabel.setText("Итого: 0.00 руб.")
        self._connect_signals()
        self._apply_currency(self.ui.currencyCombo.currentText())
        self.statusBar().showMessage("Готово к работе")

    # -- настройка ---------------------------------------------------------
    def _connect_signals(self) -> None:
        # lambda нужна потому, что сигнал clicked передаёт флаг checked
        self.ui.calcButton.clicked.connect(lambda: self.calculate())
        self.ui.clearButton.clicked.connect(lambda: self.clear_form())
        self.ui.aboutButton.clicked.connect(lambda: self.show_about())
        self.ui.exitButton.clicked.connect(self.close)
        self.ui.currencyCombo.currentTextChanged.connect(self._apply_currency)
        self.ui.discountSlider.valueChanged.connect(self._update_discount_label)
        self.ui.historyList.itemDoubleClicked.connect(self._restore_from_history)

    def _apply_currency(self, currency: str) -> None:
        """При смене валюты подставляется курс по умолчанию."""
        rate = CURRENCY_RATES.get(currency, 1.0)
        self.ui.rateSpin.setValue(rate)
        self.ui.rateSpin.setEnabled(currency != "RUB")

    def _update_discount_label(self, value: int) -> None:
        self.ui.discountLabel.setText(f"{value} %")

    # -- проверка исходных данных -----------------------------------------
    def _read_inputs(self) -> dict:
        name = self.ui.nameEdit.text().strip()
        price_text = self.ui.priceEdit.text().strip().replace(",", ".")
        price_text = price_text.replace(" ", "").replace("\u00a0", "")

        if not price_text:
            raise ValidationError("Поле «Цена за единицу» не заполнено.")
        try:
            price = float(price_text)
        except (TypeError, ValueError):
            raise ValidationError(
                "Цена должна быть числом, например 89990 или 89990.50."
            )
        if price <= 0:
            raise ValidationError("Цена должна быть больше нуля.")
        if price > 10_000_000:
            raise ValidationError("Цена слишком велика: не более 10 000 000.")

        rate = float(self.ui.rateSpin.value())
        if rate <= 0:
            raise ValidationError("Курс валюты должен быть больше нуля.")

        quantity = int(self.ui.qtySpin.value())
        if quantity <= 0:
            raise ValidationError("Количество должно быть не меньше единицы.")

        if self.ui.radioWholesale.isChecked():
            client_type = "wholesale"
        elif self.ui.radioPartner.isChecked():
            client_type = "partner"
        else:
            client_type = "retail"

        return {
            "name": name or "Без названия",
            "price": price,
            "currency": self.ui.currencyCombo.currentText(),
            "rate": rate,
            "quantity": quantity,
            "client_type": client_type,
            "slider_discount": self.ui.discountSlider.value() / 100.0,
            "delivery": self.ui.deliveryCheck.isChecked(),
            "insurance": self.ui.insuranceCheck.isChecked(),
        }

    # -- расчёт ------------------------------------------------------------
    def _calculate_total(self, data: dict) -> dict:
        subtotal = data["price"] * data["rate"] * data["quantity"]
        discount_rate = min(
            CLIENT_DISCOUNTS[data["client_type"]] + data["slider_discount"],
            MAX_TOTAL_DISCOUNT,
        )
        discount_value = subtotal * discount_rate
        after_discount = subtotal - discount_value
        insurance_value = after_discount * INSURANCE_RATE if data["insurance"] else 0.0
        delivery_value = DELIVERY_PRICE if data["delivery"] else 0.0
        total = after_discount + insurance_value + delivery_value
        if total < 0:                                   # страховка от «минуса»
            raise ArithmeticError("Итоговая сумма получилась отрицательной.")
        return {
            "subtotal": subtotal,
            "discount_rate": discount_rate,
            "discount_value": discount_value,
            "after_discount": after_discount,
            "insurance_value": insurance_value,
            "delivery_value": delivery_value,
            "total": total,
        }

    @safe_slot
    def calculate(self) -> None:
        data = self._read_inputs()
        result = self._calculate_total(data)

        self.ui.totalLabel.setText(f"Итого: {format_money(result['total'])} руб.")
        self.ui.resultEdit.setPlainText(self._build_report(data, result))
        self.ui.progressBar.setValue(int(round(result["discount_rate"] * 100 / MAX_TOTAL_DISCOUNT * 100)))
        self.statusBar().showMessage(
            f"Расчёт выполнен: {datetime.now().strftime('%H:%M:%S')}", 5000
        )
        self._add_to_history(data, result)

    @staticmethod
    def _build_report(data: dict, result: dict) -> str:
        lines = [
            f"Наименование:        {data['name']}",
            f"Цена за единицу:     {format_money(data['price'])} {data['currency']}",
            f"Курс валюты:         {data['rate']:.2f} руб. за 1 {data['currency']}",
            f"Количество:          {data['quantity']} шт.",
            "",
            f"Стоимость товара:    {format_money(result['subtotal'])} руб.",
            f"Скидка ({result['discount_rate'] * 100:.0f} %):        "
            f"-{format_money(result['discount_value'])} руб.",
            f"Доставка:            +{format_money(result['delivery_value'])} руб.",
            f"Страхование (2 %):   +{format_money(result['insurance_value'])} руб.",
            "-" * 46,
            f"ИТОГО К ОПЛАТЕ:      {format_money(result['total'])} руб.",
        ]
        return "\n".join(lines)

    def _add_to_history(self, data: dict, result: dict) -> None:
        item = (
            f"{datetime.now().strftime('%H:%M:%S')}  |  {data['name'][:28]}  |  "
            f"{data['quantity']} шт.  |  {format_money(result['total'])} руб."
        )
        self.ui.historyList.insertItem(0, item)

    # -- прочие действия ---------------------------------------------------
    @safe_slot
    def clear_form(self) -> None:
        self.ui.nameEdit.clear()
        self.ui.priceEdit.clear()
        self.ui.qtySpin.setValue(1)
        self.ui.discountSlider.setValue(0)
        self.ui.deliveryCheck.setChecked(False)
        self.ui.insuranceCheck.setChecked(False)
        self.ui.radioRetail.setChecked(True)
        self.ui.currencyCombo.setCurrentText("RUB")
        self.ui.resultEdit.clear()
        self.ui.totalLabel.setText("Итого: 0.00 руб.")
        self.ui.progressBar.setValue(0)
        self.statusBar().showMessage("Форма очищена", 3000)

    @safe_slot
    def show_about(self) -> None:
        dialog = AboutDialog(self)
        dialog.exec_()

    @safe_slot
    def _restore_from_history(self, item) -> None:
        self.statusBar().showMessage(f"Выбрано: {item.text()}", 4000)

    def closeEvent(self, event) -> None:
        """Подтверждение выхода: защита от случайного закрытия."""
        answer = QtWidgets.QMessageBox.question(
            self,
            "Завершение работы",
            "Закрыть приложение?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if answer == QtWidgets.QMessageBox.Yes:
            event.accept()
        else:
            event.ignore()


# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------
def handle_uncaught_exception(exc_type, exc_value, exc_tb):
    """Глобальный перехватчик: ошибка показывается в диалоге, окно не падает."""
    message = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    logging.error("Необработанное исключение:\n%s", message)
    QtWidgets.QMessageBox.critical(
        None,
        "Непредвиденная ошибка",
        f"{exc_type.__name__}: {exc_value}\n\nПриложение продолжает работу.",
    )


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format=LOG_FORMAT,
        filename="app.log",
        encoding="utf-8",
    )
    sys.excepthook = handle_uncaught_exception

    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Калькулятор стоимости заказа")
    app.setWindowIcon(app.style().standardIcon(QtWidgets.QStyle.SP_ComputerIcon))

    window = CalculatorWindow()
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
