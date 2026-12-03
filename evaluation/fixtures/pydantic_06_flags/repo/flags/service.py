from flags.models import Flag


def save(payload):
    """Only the fields the caller set are stored."""
    return Flag.parse_obj(payload).dict(exclude_unset=True)


def is_on(payload, bucket):
    flag = Flag.parse_obj(payload)
    return flag.enabled and bucket < flag.rollout


def try_rename(payload, name):
    """Flags are immutable once created."""
    flag = Flag.parse_obj(payload)
    try:
        flag.name = name
    except TypeError:
        return "locked"
    return flag.name
