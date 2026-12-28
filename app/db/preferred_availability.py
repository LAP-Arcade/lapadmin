from . import Column, ForeignKey, Table, column
from .availability import Availability


class PreferredAvailability(Table):
    member_id = column(ForeignKey("members.id"), primary_key=True)
    # 0 == Monday
    weekday: Column[int] = column(primary_key=True)
    type: Column[Availability.Type]
