"""Generate deterministic, realistic baseline datasets for NovaMart ETL."""

from pathlib import Path

import numpy as np
import pandas as pd


SEED = 20260404
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"


def build_datasets() -> dict[str, pd.DataFrame]:
    """Build all four related retail datasets from a fixed random seed."""
    rng = np.random.default_rng(SEED)

    first_names = [
        "Aarav", "Aditi", "Ananya", "Arjun", "Diya", "Ishaan", "Kavya",
        "Meera", "Neha", "Rohan", "Saanvi", "Vikram", "Priya", "Rahul",
        "Kiran", "Nisha", "Aditya", "Pooja", "Siddharth", "Tanvi",
    ]
    last_names = [
        "Sharma", "Patel", "Iyer", "Reddy", "Singh", "Mehta", "Nair",
        "Gupta", "Kulkarni", "Das", "Joshi", "Verma", "Khan", "Rao",
        "Menon", "Chopra", "Pillai", "Bose", "Desai", "Kapoor",
    ]
    cities = [
        "Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai", "Pune",
        "Ahmedabad", "Kolkata", "Jaipur", "Kochi", "Lucknow", "Indore",
    ]

    names = [f"{rng.choice(first_names)} {rng.choice(last_names)}" for _ in range(100)]
    customers = pd.DataFrame({
        "customer_id": [f"C{i:04d}" for i in range(1, 101)],
        "customer_name": names,
        "email": [f"{name.lower().replace(' ', '.')}{i:03d}@example.in" for i, name in enumerate(names, 1)],
        "city": rng.choice(cities, size=100),
        "registration_date": pd.to_datetime(
            rng.integers(pd.Timestamp("2021-01-01").value // 10**9,
                         pd.Timestamp("2026-01-01").value // 10**9, size=100),
            unit="s",
        ).strftime("%Y-%m-%d"),
    })

    product_catalog = [
        ("Basmati Rice 5kg", "Grocery", 649), ("Toor Dal 1kg", "Grocery", 189),
        ("Sunflower Oil 1L", "Grocery", 159), ("Whole Wheat Atta 5kg", "Grocery", 279),
        ("Assam Tea 500g", "Grocery", 325), ("Filter Coffee 500g", "Grocery", 410),
        ("Jaggery Powder 1kg", "Grocery", 115), ("Mixed Pickle 500g", "Grocery", 145),
        ("Dark Chocolate 100g", "Grocery", 120), ("Almonds 500g", "Grocery", 499),
        ("Cotton Kurta", "Apparel", 899), ("Denim Jeans", "Apparel", 1499),
        ("Cotton Saree", "Apparel", 1899), ("Kids School Uniform Set", "Apparel", 799),
        ("Running Shoes", "Footwear", 2299), ("Leather Sandals", "Footwear", 1199),
        ("Canvas Sneakers", "Footwear", 1599), ("Kids Sports Shoes", "Footwear", 999),
        ("Steel Pressure Cooker 5L", "Home & Kitchen", 2499),
        ("Non-stick Tawa", "Home & Kitchen", 899), ("Mixer Grinder 750W", "Home & Kitchen", 3499),
        ("Stainless Steel Dinner Set", "Home & Kitchen", 1999),
        ("Cotton Bedsheet Double", "Home & Kitchen", 1299), ("LED Desk Lamp", "Home & Kitchen", 799),
        ("Storage Container Set", "Home & Kitchen", 599), ("Water Bottle 1L", "Home & Kitchen", 349),
        ("Bluetooth Earbuds", "Electronics", 2999), ("Wireless Mouse", "Electronics", 799),
        ("Power Bank 10000mAh", "Electronics", 1599), ("USB-C Fast Charger", "Electronics", 999),
        ("Smartphone 128GB", "Electronics", 16999), ("HDMI Cable 2m", "Electronics", 449),
        ("Cricket Bat", "Sports & Outdoors", 1799), ("Yoga Mat", "Sports & Outdoors", 699),
        ("Badminton Racket", "Sports & Outdoors", 1299), ("Insulated Casserole", "Home & Kitchen", 1099),
        ("Face Moisturizer 100ml", "Personal Care", 399), ("Herbal Shampoo 650ml", "Personal Care", 349),
        ("Sunscreen SPF 50", "Personal Care", 549), ("Electric Toothbrush", "Personal Care", 1199),
        ("Baby Diapers Pack", "Baby & Kids", 899), ("Building Blocks Set", "Baby & Kids", 1299),
        ("School Backpack", "Baby & Kids", 1099), ("Story Books Set", "Baby & Kids", 599),
        ("Car Phone Holder", "Automotive", 499), ("Microfiber Cleaning Cloths", "Automotive", 299),
        ("Indoor Money Plant", "Home & Garden", 249), ("Garden Tool Set", "Home & Garden", 799),
        ("Dog Food 3kg", "Pet Supplies", 1299), ("Cat Litter 5kg", "Pet Supplies", 699),
    ]
    products = pd.DataFrame(product_catalog, columns=["product_name", "category", "standard_price"])
    products.insert(0, "product_id", [f"P{i:04d}" for i in range(1, 51)])
    products["active_flag"] = rng.choice(["Y", "N"], size=50, p=[0.92, 0.08])

    store_rows = [
        ("Mumbai Andheri", "Mumbai", "West"), ("Delhi Connaught Place", "Delhi", "North"),
        ("Bengaluru Indiranagar", "Bengaluru", "South"), ("Hyderabad Banjara Hills", "Hyderabad", "South"),
        ("Chennai T Nagar", "Chennai", "South"), ("Pune Koregaon Park", "Pune", "West"),
        ("Ahmedabad Satellite", "Ahmedabad", "West"), ("Kolkata Salt Lake", "Kolkata", "East"),
        ("Jaipur C Scheme", "Jaipur", "North"), ("Kochi Edappally", "Kochi", "South"),
    ]
    stores = pd.DataFrame(store_rows, columns=["store_name", "city", "region"])
    stores.insert(0, "store_id", [f"S{i:03d}" for i in range(1, 11)])

    order_count = 500
    order_product_indices = rng.integers(0, len(products), size=order_count)
    order_products = products.iloc[order_product_indices].reset_index(drop=True)
    quantities = rng.integers(1, 11, size=order_count)
    unit_prices = np.maximum(
        1, np.rint(order_products["standard_price"].to_numpy() * rng.uniform(0.95, 1.05, size=order_count))
    ).astype(int)
    gross = quantities * unit_prices
    discounts = np.floor(gross * rng.uniform(0, 0.21, size=order_count) * 100) / 100
    orders = pd.DataFrame({
        "order_id": [f"O{i:06d}" for i in range(1, order_count + 1)],
        "order_date": pd.to_datetime(
            rng.integers(pd.Timestamp("2025-01-01").value // 10**9,
                         pd.Timestamp("2026-01-01").value // 10**9, size=order_count),
            unit="s",
        ).strftime("%Y-%m-%d"),
        "customer_id": rng.choice(customers["customer_id"], size=order_count),
        "product_id": order_products["product_id"],
        "quantity": quantities,
        "unit_price": unit_prices,
        "discount": discounts,
        "store_id": rng.choice(stores["store_id"], size=order_count),
    })

    return {
        "customers.csv": customers,
        "products.csv": products,
        "stores.csv": stores,
        "sales_orders.csv": orders,
    }


def validate_datasets(datasets: dict[str, pd.DataFrame]) -> None:
    """Fail fast if any baseline dataset violates its schema or business rules."""
    expected = {
        "customers.csv": (100, ["customer_id", "customer_name", "email", "city", "registration_date"], "customer_id"),
        "products.csv": (50, ["product_id", "product_name", "category", "standard_price", "active_flag"], "product_id"),
        "stores.csv": (10, ["store_id", "store_name", "city", "region"], "store_id"),
        "sales_orders.csv": (500, ["order_id", "order_date", "customer_id", "product_id", "quantity", "unit_price", "discount", "store_id"], "order_id"),
    }
    for filename, (row_count, columns, primary_key) in expected.items():
        frame = datasets[filename]
        assert len(frame) == row_count, f"{filename}: expected {row_count} rows"
        assert frame.columns.tolist() == columns, f"{filename}: column mismatch"
        assert frame.isna().sum().sum() == 0, f"{filename}: null values found"
        assert frame[primary_key].is_unique, f"{filename}: duplicate primary keys found"

    customers, products, stores, orders = (datasets[name] for name in (
        "customers.csv", "products.csv", "stores.csv", "sales_orders.csv"
    ))
    assert orders["customer_id"].isin(customers["customer_id"]).all(), "Unknown customer reference"
    assert orders["product_id"].isin(products["product_id"]).all(), "Unknown product reference"
    assert orders["store_id"].isin(stores["store_id"]).all(), "Unknown store reference"
    assert (orders["quantity"] > 0).all() and np.equal(orders["quantity"] % 1, 0).all(), "Invalid quantity"
    assert (orders["unit_price"] > 0).all(), "Invalid unit price"
    assert (orders["discount"] >= 0).all(), "Negative discount"
    assert (orders["discount"] <= orders["quantity"] * orders["unit_price"]).all(), "Discount exceeds gross amount"
    for filename, date_column in (("customers.csv", "registration_date"), ("sales_orders.csv", "order_date")):
        parsed = pd.to_datetime(datasets[filename][date_column], format="%Y-%m-%d", errors="raise")
        assert parsed.dt.strftime("%Y-%m-%d").equals(datasets[filename][date_column]), f"Invalid date format in {filename}"


def main() -> None:
    datasets = build_datasets()
    validate_datasets(datasets)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for filename, frame in datasets.items():
        frame.to_csv(OUTPUT_DIR / filename, index=False)
        print(f"\n{filename}: rows={len(frame)}, columns={frame.columns.tolist()}")
        print(f"Null counts: {frame.isna().sum().to_dict()}")
        print(f"Duplicate row count: {frame.duplicated().sum()}")
        print(f"Duplicate primary key count: {frame.iloc[:, 0].duplicated().sum()}")

    print("\nValidation results:")
    print("PASS: expected row counts and column schemas")
    print("PASS: no nulls or duplicate primary keys")
    print("PASS: customer, product, and store references resolve")
    print("PASS: quantities and unit prices are positive")
    print("PASS: discounts are non-negative and no greater than gross amounts")
    print("PASS: registration and order dates use valid YYYY-MM-DD values")


if __name__ == "__main__":
    main()
