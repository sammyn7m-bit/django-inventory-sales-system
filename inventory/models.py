from django.db import models
from django.db.models import Sum


class Supplier(models.Model):
    name = models.CharField(max_length = 200)
    email = models.EmailField(unique = True, null = True, blank = True)
    phone = models.CharField(max_length = 20)

    def __str__(self):
        return self.name


# products model
class Product(models.Model):
    name = models.CharField(max_length=200)
    sku = models.CharField(
        max_length=100,
        unique=True,
        verbose_name="stock keeping unit"
    )
    cost_price = models.DecimalField(max_digits=10, decimal_places=2)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    description = models.TextField(blank=True)
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="products"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    image = models.ImageField(
        upload_to="products/",
        blank=True,
        null=True
    )

    image_path = models.CharField(
        max_length=500,
        blank=True,
        default=""
    )


    class Meta:
        """ validate cost/selling price theough the db  """
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cost_price__gte=0),
                name="product_cost_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(selling_price__gte=0),
                name="product_selling_price_nonnegative",
            ),
        ]

        indexes = [
          models.Index(
          fields=["name"],
          name="product_name_idx",
         ),
          models.Index(
          fields=["is_active"],
          name="product_active_idx",
          ),
        ]


    @property
    def stock_on_hand(self):
        return self.movements.aggregate(total=Sum("qty_change"))["total"] or 0

    @property
    def is_low_stock(self):
        """
        Return whether the current inventory has reached
        the configured low-stock threshold.
        """
        return self.stock_on_hand <= self.low_stock_threshold


    def __str__(self):
        return f"{self.name} ({self.sku})"



# check sales aof stock
class StockMovement(models.Model):
    RECEIPT = "RECEIPT"
    SALE = "SALE"
    ADJUSTMENT = "ADJUSTMENT"

    TYPES =[
     (RECEIPT, "Receipt"),
     (SALE, "Sale"),
     (ADJUSTMENT, "Adjustment"),]

    product = models.ForeignKey(Product,
              on_delete=models.PROTECT,
              related_name="movements")

    movement_date = models.DateTimeField(auto_now_add=True)

    movement_type = models.CharField(max_length=20, choices=TYPES)

    qty_change = models.IntegerField()

    note = models.TextField(blank=True)


    class Meta:
        constraints = [
          models.CheckConstraint(
            condition=(
                models.Q(
                    movement_type="RECEIPT",
                    qty_change__gt=0,
                )
                | models.Q(
                    movement_type="SALE",
                    qty_change__lt=0,
                )
                | models.Q(
                    movement_type="ADJUSTMENT",
                    qty_change__gt=0,
                )
                | models.Q(
                    movement_type="ADJUSTMENT",
                    qty_change__lt=0,
                )
            ),
            name="valid_stocknano_movement_quantity",
        ),
    ]


        indexes = [
           models.Index(
           fields=["product", "movement_date"],
           name="movement_product_date_idx",
          ),
           models.Index(
           fields=["movement_type", "movement_date"],
           name="movement_type_date_idx",
          ),
       ]

    def __str__(self):
        return f"{self.product.sku} {self.movement_type} {self.qty_change}"

