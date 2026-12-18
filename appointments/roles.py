from .models import PlannerProfile, ServicePoint


def role(user):
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return "Administrator"
    names = set(user.groups.filter(name__in=["Customer", "Planner"]).values_list("name", flat=True))
    if names == {"Customer"} and hasattr(user, "person"):
        return "Customer"
    if names == {"Planner"} and PlannerProfile.objects.filter(user=user, active=True).exists():
        return "Planner"
    return None


def scoped_points(user):
    qs = ServicePoint.objects.select_related("premise__dispatch_group__area", "premise__account__person__user")
    kind = role(user)
    if kind == "Administrator":
        return qs
    if kind == "Customer":
        return qs.filter(premise__account__person__user=user)
    if kind == "Planner":
        return qs.filter(premise__dispatch_group__area__plannerprofile__user=user, premise__dispatch_group__area__plannerprofile__active=True)
    return qs.none()


def allowed_fa_types(user):
    kind = role(user)
    if kind == "Customer":
        return ("SMRP",)
    if kind in ("Planner", "Administrator"):
        return ("SMRP", "MINV", "LKINV")
    return ()
