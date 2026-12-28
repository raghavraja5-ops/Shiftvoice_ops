"""Who can do what. One table, checked on the server for taps and for speech alike."""

ROLES = {"staff": "Staff", "manager": "Manager", "owner": "Owner"}

ALL, LEAD, OWNER = {"staff", "manager", "owner"}, {"manager", "owner"}, {"owner"}
PERMS = {
    "own.view": ("See own shifts and pay record", ALL),
    "own.shift": ("Confirm or give up own shift", ALL),
    "own.advance": ("Ask for an advance", {"staff", "manager"}),
    "roster.view": ("See everyone's shifts", LEAD),
    "roster.edit": ("Change the roster", LEAD),
    "cover.run": ("Call people to cover a shift", LEAD),
    "pay.view": ("See staff pay records", LEAD),
    "pay.approve": ("Approve advances and the pay list", LEAD),
    "calls.view": ("Read calls about shifts", LEAD),
    "calls.all": ("Read calls that staff and managers start", OWNER),
    "kitchen.count": ("Say what's finished or low", ALL),
    "kitchen.view": ("See the kitchen and deliveries", LEAD),
    "delivery.count": ("Say what a supplier brought", ALL),
    "delivery.settle": ("Settle a delivery and upload purchase bills", LEAD),
    "handover.write": ("Leave and read handover notes", LEAD),
    "studio.make": ("Make and send short briefs in Content Studio", LEAD),
    "team.manage": ("Add and remove people", LEAD),
    "flows.run": ("Call the whole team with a message, or start a stock count", LEAD),
    "flows.change": ("Choose which calls run by themselves, and when", OWNER),
    "rules.change": ("Change the limits", OWNER),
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
        raise Denied(perm, "That belongs to the other outlet." if person["role"] in PERMS[perm][1] else None)


def sees_pay(viewer, person):
    """Own pay always. A manager sees the staff at their outlet, never another manager. The owner sees all."""
    if viewer["id"] == person["id"] or viewer["role"] == "owner":
        return True
    return viewer["role"] == "manager" and person["role"] == "staff" and person["outlet"] == viewer["outlet"]


PRIVATE = ("talk", "brief")  # a call someone starts themselves, and a summary made for one person


def reads_call(viewer, call):
    """A manager reads the calls their outlet's staff get, and their own. The owner reads every call, also the ones people start themselves."""
    if viewer["role"] == "staff":
        return False
    return viewer["role"] == "owner" or viewer["id"] == call["person"] or call["kind"] not in PRIVATE and can(viewer, "calls.view", call["outlet"])


def can_manage(viewer, role, outlet):
    if viewer["role"] == "owner":
        return True
    return viewer["role"] == "manager" and role == "staff" and outlet == viewer["outlet"]


def matrix():
    return [{"id": k, "what": v[0], "roles": [r for r in ROLES if r in v[1]]} for k, v in PERMS.items()]
