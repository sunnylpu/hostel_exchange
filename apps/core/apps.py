from django.apps import AppConfig

class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"

    def ready(self):
        # Python 3.14 compatibility patch for django.template.context.BaseContext.__copy__
        try:
            from django.template.context import BaseContext
            from copy import copy
            test_obj = BaseContext()
            copy(test_obj)
        except Exception:
            from django.template.context import BaseContext
            def _base_context_copy(self):
                cls = self.__class__
                duplicate = cls.__new__(cls)
                duplicate.__dict__.update(self.__dict__)
                duplicate.dicts = self.dicts[:]
                return duplicate
            BaseContext.__copy__ = _base_context_copy
