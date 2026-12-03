from accounts.models import Account


def register(payload):
    """Create an account and return it in stored form."""
    return Account.parse_obj(payload).dict()


def display_name(payload):
    """Label shown in the admin list."""
    account = Account.parse_obj(payload)
    return f"{account.username} <{account.email}>"
