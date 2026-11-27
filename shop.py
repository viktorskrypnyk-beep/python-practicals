# Код підготовлено за допомогою ChatGPT як навчальний приклад.
"""Навчальний приклад: консольний магазин. Використовуйте вигадані дані."""
import argparse
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass
class Product:
    code: str
    name: str
    description: str
    price: str  # У JSON ціна зберігається текстом, щоб не втрачати копійки.


@dataclass
class StockEntry:
    code: str
    qty: int


@dataclass
class Customer:
    code: str
    name: str
    address: str
    phone: str


@dataclass
class Order:
    number: int
    date_time: str
    customer_code: str
    items: list
    total: str


def required(value, field):
    value = value.strip()
    if not value:
        raise ValueError(f"Поле «{field}» не може бути порожнім.")
    return value


def money(value):
    """Перевіряє суму і повертає рядок із двома знаками після коми."""
    try:
        price = Decimal(str(value).strip().replace(",", "."))
        if not price.is_finite() or price < 0:
            raise ValueError
        rounded = price.quantize(Decimal("0.01"))
        if price != rounded:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError("Вкажіть невід’ємну суму з точністю до копійок.") from None
    return f"{rounded:.2f}"


def positive_qty(qty):
    if type(qty) is not int or qty <= 0:
        raise ValueError("Кількість має бути цілим числом більше нуля.")
    return qty


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.products = {}
        self.stock = {}
        self.customers = {}
        self.orders = []
        self.load()

    def load(self):
        if not self.path.exists():
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.products = {row["code"]: Product(**row) for row in data["products"]}
        self.stock = {row["code"]: StockEntry(**row) for row in data["stock"]}
        self.customers = {row["code"]: Customer(**row) for row in data["customers"]}
        self.orders = [Order(**row) for row in data["orders"]]

    def save(self):
        data = {
            "products": [asdict(p) for p in self.products.values()],
            "stock": [asdict(s) for s in self.stock.values()],
            "customers": [asdict(c) for c in self.customers.values()],
            "orders": [asdict(o) for o in self.orders],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Спершу пишемо тимчасову копію: старий файл не постраждає при помилці запису.
        tmp_path = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False
            ) as file:
                tmp_path = Path(file.name)
                json.dump(data, file, ensure_ascii=False, indent=2)
            tmp_path.replace(self.path)
        finally:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink()

    def add_product(self, code, name, description, price):
        code = required(code, "код товару")
        if code in self.products:
            raise ValueError("Товар з таким кодом уже існує.")
        self.products[code] = Product(code, required(name, "назва"), description.strip(), money(price))
        self.stock[code] = StockEntry(code, 0)
        self.save()

    def increase_stock(self, code, qty):
        qty = positive_qty(qty)
        self.check_stock(code)
        self.stock[code].qty += qty
        self.save()

    def add_customer(self, code, name, address, phone):
        code = required(code, "код клієнта")
        if code in self.customers:
            raise ValueError("Клієнт із таким кодом уже існує.")
        self.customers[code] = Customer(
            code, required(name, "ім’я"), required(address, "адреса"), required(phone, "телефон")
        )
        self.save()

    def check_stock(self, code):
        if code not in self.stock:
            raise ValueError(f"Немає товару з кодом {code}.")
        return self.stock[code].qty

    def list_products(self):
        return list(self.products.values())

    def list_customers(self):
        return list(self.customers.values())

    def create_order(self, customer_code, items):
        if customer_code not in self.customers:
            raise ValueError("Клієнта з таким кодом не знайдено.")

        # Однакові коди об'єднуємо: перевірити треба сумарну кількість товару.
        quantities = {}
        for code, qty in items:
            quantities[code] = quantities.get(code, 0) + positive_qty(qty)
        if not quantities:
            raise ValueError("Замовлення має містити хоча б один товар.")

        order_items = []
        total = Decimal("0.00")
        for code, qty in quantities.items():
            available = self.check_stock(code)
            if qty > available:
                raise ValueError(f"Товар {code}: потрібно {qty}, в наявності {available}.")
            product = self.products[code]
            line_total = Decimal(product.price) * qty
            total += line_total
            order_items.append({
                "code": code, "name": product.name, "qty": qty,
                "unit_price": product.price, "subtotal": money(line_total),
            })

        # До цього моменту залишки не змінювалися: всі рядки вже перевірені.
        order = Order(
            max((old.number for old in self.orders), default=0) + 1,
            datetime.now().astimezone().isoformat(timespec="seconds"),
            customer_code, order_items, money(total),
        )
        for code, qty in quantities.items():
            self.stock[code].qty -= qty
        self.orders.append(order)
        self.save()
        return order


MENU = """
1. Додати товар
2. Збільшити залишок товару
3. Додати клієнта
4. Створити замовлення
5. Переглянути товари
6. Перевірити залишок
7. Переглянути клієнтів
8. Переглянути замовлення
0. Вийти"""


def console(store):
    while True:
        print(MENU)
        try:
            command = input("Ваш вибір: ").strip()
            if command == "0":
                return
            if command == "1":
                store.add_product(input("Код: "), input("Назва: "),
                                  input("Опис: "), input("Ціна, грн: "))
                print("Товар додано.")
            elif command == "2":
                store.increase_stock(input("Код: ").strip(), int(input("Кількість: ")))
                print("Залишок збільшено.")
            elif command == "3":
                store.add_customer(input("Код: "), input("Ім’я: "),
                                   input("Адреса: "), input("Телефон: "))
                print("Клієнта додано.")
            elif command == "4":
                customer_code = input("Код клієнта: ").strip()
                items = []
                while True:
                    code = input("Код товару (Enter — завершити): ").strip()
                    if not code:
                        break
                    items.append((code, int(input("Кількість: "))))
                order = store.create_order(customer_code, items)
                print(f"Замовлення №{order.number}: {order.total} грн.")
            elif command == "5":
                products = store.list_products()
                for p in products:
                    print(f"{p.code} | {p.name} | {p.description} | {p.price} грн")
                if not products:
                    print("Список товарів порожній.")
            elif command == "6":
                print(f"Залишок: {store.check_stock(input('Код: ').strip())} шт.")
            elif command == "7":
                customers = store.list_customers()
                for c in customers:
                    print(f"{c.code} | {c.name} | {c.address} | {c.phone}")
                if not customers:
                    print("Список клієнтів порожній.")
            elif command == "8":
                for order in store.orders:
                    print(f"№{order.number} | {order.date_time} | клієнт {order.customer_code} | {order.total} грн")
                    for item in order.items:
                        print(f"  {item['code']} | {item['name']} | {item['qty']} шт. | {item['subtotal']} грн")
                if not store.orders:
                    print("Замовлень ще немає.")
            else:
                print("Оберіть пункт меню від 0 до 8.")
        except (ValueError, InvalidOperation) as error:
            print(f"Помилка: {error}")
        except EOFError:
            return


def main():
    parser = argparse.ArgumentParser(description="Навчальний консольний магазин")
    parser.add_argument("--data", type=Path, default=Path(__file__).with_name("shop_data.json"))
    args = parser.parse_args()
    try:
        store = Store(args.data)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Не вдалося прочитати дані: {error}")
        return 1
    try:
        console(store)
    except OSError as error:
        print(f"Не вдалося зберегти зміни: {error}")
        return 1
    except KeyboardInterrupt:
        print("\nВихід.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
