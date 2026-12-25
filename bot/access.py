"""Who can do what. One table, checked on the server for taps and for speech alike."""

ROLES = {"cook": "Cook", "counter": "Counter", "waiter": "Waiter", "manager": "Manager", "owner": "Owner"}

A = set(ROLES)
PERMS = {
    "stock.view": ("See what is finished", A),
    "stock.report": ("Say a dish is finished or back", {"cook", "manager", "owner"}),
    "stock.ask": ("Ask the kitchen to check a dish", {"counter", "waiter"}),
    "demand.note": ("Note that a guest asked for a finished dish", {"counter", "waiter", "manager", "owner"}),
    "task.done": ("Mark a dish off on Swiggy or Zomato", {"counter", "manager", "owner"}),
    "order.table": ("Change a table's order", {"waiter", "manager", "owner"}),
    "order.delivery": ("Change a delivery order", {"counter", "manager", "owner"}),
    "booking.view": ("See bookings", {"waiter", "counter", "manager", "owner"}),
    "money.view": ("See prices and totals", {"waiter", "counter", "manager", "owner"}),
    "supplier.approve": ("Approve supplier orders", {"manager", "owner"}),
    "report.view": ("See the night's numbers", {"manager", "owner"}),
    "team.manage": ("Add and remove staff", {"manager", "owner"}),
    "log.view": ("See who did what", {"manager", "owner"}),
    "rules.change": ("Change the restaurant's rules", {"owner"}),
}


class Denied(Exception):
    def __init__(self, perm, why=None):
        self.perm = perm
        super().__init__(why or "Your role can't do that: " + PERMS[perm][0].lower() + ".")


def can(person, perm, outlet=None):
    if person["role"] not in PERMS[perm][1]:
        return False
    return outlet is None or person["outlet"] is None or person["outlet"] == outlet


def need(person, perm, outlet=None):
    if not can(person, perm, outlet):
        if person["role"] in PERMS[perm][1]:
            raise Denied(perm, "That belongs to the other outlet.")
        raise Denied(perm)


def can_manage(person, role, outlet):
    """Managers add floor staff at their own outlet. Only the owner makes managers and owners."""
    if person["role"] == "owner":
        return True
    return person["role"] == "manager" and role in {"cook", "counter", "waiter"} and outlet == person["outlet"]


def matrix():
    return [{"id": k, "what": v[0], "roles": [r for r in ROLES if r in v[1]]} for k, v in PERMS.items()]
