
from django.contrib.sitemaps import Sitemap

from .models import Product


class StaticViewSitemap(Sitemap):
    priority = 0.7
    changefreq = "monthly"

    def items(self):
        return [
            "/",
            "/shop",
            "/delivery-information",
            "/returns-refunds",
            "/contact-support",
        ]

    def location(self, item):
        return item


class ProductSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return Product.objects.filter(
            status="active",
            category__is_active=True,
            brand__is_active=True,
        ).select_related(
            "category",
            "brand",
        )

    def location(self, product):
        return f"/products/{product.slug}"

    def lastmod(self, product):
        return product.updated_at
