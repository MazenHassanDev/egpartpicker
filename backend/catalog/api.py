from typing import Annotated, Literal

from django.shortcuts import get_object_or_404
from ninja import Field, Router, Schema

from .models import Category, Cpu, Motherboard, Product

router = Router()

MODELS = {
    Category.CPU: Cpu,
    Category.MOTHERBOARD: Motherboard,
}


class SocketedSpecs(Schema):
    socket: str | None

    @staticmethod
    def resolve_socket(product):
        return product.socket and product.socket.name


class CpuSpecs(SocketedSpecs):
    cores: int | None
    threads: int | None
    base_clock_mhz: int | None
    boost_clock_mhz: int | None
    tdp_watts: int | None
    integrated_graphics: bool | None
    cooler_included: bool | None


class MotherboardSpecs(SocketedSpecs):
    motherboard_chipset: str | None
    form_factor: str | None
    memory_type: str | None
    memory_slots: int | None
    max_memory_gb: int | None
    m2_slots: int | None
    sata_ports: int | None


class ProductBase(Schema):
    id: int
    manufacturer: str
    name: str
    part_number: str

    @staticmethod
    def resolve_specs(product):
        # Specs are columns on the Product itself; the API groups them.
        return product


class CpuOut(ProductBase):
    category: Literal["cpu"]
    specs: CpuSpecs


class MotherboardOut(ProductBase):
    category: Literal["motherboard"]
    specs: MotherboardSpecs


ProductOut = Annotated[CpuOut | MotherboardOut, Field(discriminator="category")]


@router.get("/products", response=list[ProductOut])
def list_products(request, category: Category):
    """Every Product in a category. A spec that is null is not known."""
    return MODELS[category].objects.select_related("socket")


@router.get("/products/{int:product_id}", response=ProductOut)
def get_product(request, product_id: int):
    """One Product of any category. A spec that is null is not known."""
    category = get_object_or_404(Product, pk=product_id).category
    return MODELS[category].objects.select_related("socket").get(pk=product_id)
