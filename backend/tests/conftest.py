import pytest
from django.contrib.auth import get_user_model
from django.test import Client

REQUIRED = {
    "cpu": {"manufacturer": "AMD", "name": "Ryzen 5 7600", "part_number": "100-100001015BOX"},
    "motherboard": {
        "manufacturer": "MSI",
        "name": "PRO B650M-A WIFI",
        "part_number": "7D77-001R",
    },
}


class Maintainer:
    """Drives the admin the way the maintainer's browser does."""

    def __init__(self):
        user = get_user_model().objects.create_superuser("maintainer", password="secret")
        self.browser = Client()
        self.browser.force_login(user)

    def add_product(self, category, **fields):
        response = self.submit_new_product(category, **fields)
        assert response.status_code == 302, response.context["errors"]

    def submit_new_product(self, category, **fields):
        return self._submit(f"/admin/catalog/{category}/add/", REQUIRED[category] | fields)

    def edit_product(self, category, product_id, **fields):
        url = f"/admin/catalog/{category}/{product_id}/change/"
        response = self._submit(url, self.form_values(category, product_id) | fields)
        assert response.status_code == 302, response.context["errors"]

    def form_values(self, category, product_id):
        """What the edit screen currently shows."""
        page = self.browser.get(f"/admin/catalog/{category}/{product_id}/change/")
        form = page.context["adminform"].form
        return {
            name: "" if (value := form[name].value()) is None else value for name in form.fields
        }

    def _submit(self, url, fields):
        fields = dict(fields)
        if socket := fields.get("socket"):
            fields["socket"] = self._option_value(url, "socket", socket)
        return self.browser.post(url, fields)

    def _option_value(self, url, field, label):
        """The submitted value behind a dropdown label."""
        choices = self.browser.get(url).context["adminform"].form.fields[field].choices
        values = {str(value) for value, text in choices if label in (text, str(value))}
        assert len(values) == 1, f"{label!r} is not one option of {field}"
        return values.pop()


@pytest.fixture
def maintainer(db):
    return Maintainer()
