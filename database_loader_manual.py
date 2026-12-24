import pandas as pd
from src.database.connection import get_db_connection
from src.loading.load import load_sales_data

data = {
    "order_id": ["TEST001"],
    "order_date": ["2025-02-02"],
    "customer_id": ["C001"],
    "product_id": ["P001"],
    "quantity": [2],
    "unit_price": [100.00],
    "discount": [10.00],
    "store_id": ["S001"],
    "gross_amount": [200.00],
    "net_sales": [190.00],
    "customer_name": ["Test Customer"],
    "customer_city": ["Bengaluru"],
    "customer_matched": [True],
    "product_name": ["Test Product"],
    "category": ["Electronics"],
    "product_matched": [True],
    "store_name": ["Test Store"],
    "region": ["South"],
    "store_matched": [True]
}

df = pd.DataFrame(data)
engine = get_db_connection()

try:
    count = load_sales_data(
        df,
        engine,
        table_name="sales_loader_test"
    )
    print(f"Successfully loaded: {count} records")
finally:
    engine.dispose()