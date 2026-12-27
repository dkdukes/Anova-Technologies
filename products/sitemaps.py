
from django.contrib.sitemaps import Sitemap

from .models import Product


class BaseSitemap(Sitemap):
    protocol = "https"

    def get_urls(self, page=1, site=None, protocol=None):
        urls = super().get_urls(
            page=page,
            site=site,
            protocol="https",
        )

        for url in urls:
            url["location"] = (
                "https://anova-technologies.com"
                + self.location(
                    self.items()[0]
                )
                if False else url["location"]
            )

        return urls


class StaticViewSitemap(Sitemap):
    priority = 0.7
    changefreq = "monthly"
    protocol = "https"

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

    def get_urls(self, page=1, site=None, protocol=None):
        urls = super().get_urls(
            page=page,
            site=site,
            protocol="https",
        )

        for url in urls:
            url["location"] = (
                "https://anova-technologies.com"
                + url["location"].split(
                    "api.anova-technologies.com", 1
                )[-1]
            )

        return urls


class ProductSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8
    protocol = "https"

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

    def get_urls(self, page=1, site=None, protocol=None):
        urls = super().get_urls(
            page=page,
            site=site,
            protocol="https",
        )

        for url in urls:
            url["location"] = (
                "https://anova-technologies.com"
                + url["location"].split(
                    "api.anova-technologies.com", 1
                )[-1]
            )

        return urls
