from django.apps import AppConfig


class CatalogConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "catalog"
    verbose_name = "Catalog"

    def ready(self):
        """Import signals when app is ready."""
        import catalog.signals  # noqa: F401
        import catalog.recommendation_utils  # noqa: F401
