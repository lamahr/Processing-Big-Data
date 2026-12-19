import numpy as np
import pandas as pd
from faker import Faker

def generate_ecommerce_bi_data(n_customers: int = 3000, n_orders: int = 12000, seed: int = 42) -> dict:
    """Генерация 5-табличной BI-схемы e-commerce (вариант 5) с контролируемыми PII."""
    Faker.seed(seed)
    fake = Faker("ru_RU")
    rng = np.random.default_rng(seed)

    regions = ["Кемеровская область", "Новосибирская область", "Томская область", "Москва", "Санкт-Петербург", "Алтайский край"]
    segments = ["standard", "silver", "gold", "vip"]
    categories = ["electronics", "apparel", "shoes", "home_appliances", "accessories"]
    return_reasons = ["size_mismatch", "defective", "changed_mind", "damaged_delivery"]

    # Таблица 1: customers (клиенты)
    customers = []
    for i in range(n_customers):
        birth_year = int(rng.integers(1965, 2005))
        reg_year = int(rng.integers(2019, 2026))
        seg = str(rng.choice(segments, p=[0.50, 0.25, 0.17, 0.08]))
        customers.append({
            "customer_id": f"C-{i:06d}",
            "birth_year": birth_year,
            "region": str(rng.choice(regions, p=[0.28, 0.22, 0.15, 0.18, 0.10, 0.07])),
            "segment": seg,
            "reg_year": reg_year,
            "raw_full_name": fake.name(),
            "raw_phone": fake.phone_number(),
            "raw_address": fake.address().replace("\n", ", "),
            "raw_snils": f"{rng.integers(100,999)}-{rng.integers(100,999)}-{rng.integers(100,999)} {rng.integers(10,99)}",
        })
    df_customers = pd.DataFrame(customers)

    # Таблица 2: products (товары)
    products = []
    for p in range(300):
        cat = str(rng.choice(categories, p=[0.25, 0.30, 0.20, 0.15, 0.10]))
        base_price = float(np.round(rng.lognormal(8.2, 0.85), 2))
        products.append({
            "product_id": f"P-{p:04d}",
            "category": cat,
            "price": base_price,
            "is_fragile": int(cat in ("electronics", "home_appliances")),
        })
    df_products = pd.DataFrame(products)

    # Таблица 3: orders (заказы)
    cust_ids = df_customers["customer_id"].values
    prod_ids = df_products["product_id"].values
    prod_cat_map = dict(zip(df_products["product_id"], df_products["category"]))
    prod_price_map = dict(zip(df_products["product_id"], df_products["price"]))
    cust_seg_map = dict(zip(df_customers["customer_id"], df_customers["segment"]))
    cust_age_map = {cid: 2026 - by for cid, by in zip(df_customers["customer_id"], df_customers["birth_year"])}

    orders = []
    returns = []
    payments = []

    for o in range(n_orders):
        oid = f"O-{o:07d}"
        cid = str(rng.choice(cust_ids))
        pid = str(rng.choice(prod_ids))
        cat = prod_cat_map[pid]
        price = prod_price_map[pid]
        qty = int(rng.integers(1, 5))
        discount_pct = int(rng.choice([0, 5, 10, 15, 25], p=[0.45, 0.20, 0.15, 0.12, 0.08]))
        total_amount = round(price * qty * (1.0 - discount_pct / 100.0), 2)
        delivery_days = int(rng.integers(1, 14))

        # Закономерность целевого события (возврат): одежда/обувь, высокая скидка, долгая доставка повышают риск возврата
        logit = (
            -2.1
            + (1.25 if cat in ("apparel", "shoes") else 0.0)
            + 0.04 * discount_pct
            + 0.14 * delivery_days
            + (0.35 if qty >= 3 else 0.0)
            - (0.45 if cust_seg_map[cid] in ("gold", "vip") else 0.0)
            + (0.25 if cust_age_map[cid] < 25 else 0.0)
        )
        prob_ret = 1.0 / (1.0 + np.exp(-logit))
        is_returned = int(rng.random() < prob_ret)

        orders.append({
            "order_id": oid,
            "customer_id": cid,
            "product_id": pid,
            "quantity": qty,
            "discount_pct": discount_pct,
            "total_amount": total_amount,
            "delivery_days": delivery_days,
            "is_returned": is_returned,
        })

        # Таблица 4: payments (оплаты)
        payments.append({
            "payment_id": f"PAY-{o:07d}",
            "order_id": oid,
            "customer_id": cid,
            "payment_method": str(rng.choice(["card", "sbp", "bnpl", "wallet"], p=[0.55, 0.25, 0.12, 0.08])),
            "is_paid": int(rng.random() > 0.03),
        })

        # Таблица 5: returns (возвраты)
        if is_returned == 1:
            returns.append({
                "return_id": f"R-{len(returns):06d}",
                "order_id": oid,
                "customer_id": cid,
                "reason": str(rng.choice(return_reasons, p=[0.42, 0.22, 0.24, 0.12])),
                "refund_amount": total_amount,
            })

    return {
        "customers": df_customers,
        "products": df_products,
        "orders": pd.DataFrame(orders),
        "payments": pd.DataFrame(payments),
        "returns": pd.DataFrame(returns),
    }

if __name__ == "__main__":
    tables = generate_ecommerce_bi_data()
    for name, tdf in tables.items():
        print(f"Table '{name}': {tdf.shape}")
