"""How a pass-up's route label was resolved, shared by the resolver and the PassUp writer.

The resolved file keeps every pass-up with its original label and the rule that
resolved it. The PassUp writer keeps the matched pass-ups and those with no route
at all; the latter then fail its NOT NULL route foreign key and are dropped.
"""

from utils.route_destinations import DESTINATION_KEPT

PASSUP_LABEL_COLUMN = "Pass-Up Route Label"
PASSUP_RULE_COLUMN = "Route Resolution"
PASSUP_NO_ROUTE = "no route"
PASSUP_LOADED_RULES = (*DESTINATION_KEPT, PASSUP_NO_ROUTE)
