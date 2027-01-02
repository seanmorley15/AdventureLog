from unittest.mock import patch

from django.test import SimpleTestCase

from billing.views import _find_existing_customer_id


class ExistingCustomerTests(SimpleTestCase):
    """GHSA-prcv-454x-282v: an unverified email must not lead to somebody else's Stripe customer."""

    @patch('billing.views.stripe')
    def test_a_customer_is_found_by_user_id_only(self, stripe):
        stripe.error.StripeError = Exception
        stripe.Customer.list.return_value = {'data': [{'id': 'cus_victim'}]}
        stripe.Customer.search.return_value = {'data': []}

        self.assertIsNone(_find_existing_customer_id(7))
        stripe.Customer.list.assert_not_called()

        stripe.Customer.search.return_value = {'data': [{'id': 'cus_mine'}]}
        self.assertEqual(_find_existing_customer_id(7), 'cus_mine')
