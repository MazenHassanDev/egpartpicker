"""Asks the public API the way the website does."""


def offers(client, category="motherboard"):
    """The Offers of each Product, by part number."""
    products = client.get(f"/api/products?category={category}").json()
    return {product["part_number"]: product["offers"] for product in products}
