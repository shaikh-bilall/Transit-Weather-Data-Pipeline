"""How a pass-up's route label was resolved, shared by the resolver and the PassUp writer.

The resolved file keeps every pass-up with its original label and the rule that
resolved it; only matched pass-ups and pass-ups with no route at all are loaded.
"""

from utils.route_destinations import DESTINATION_KEPT

PASSUP_LABEL_COLUMN = "Pass-Up Route Label"
PASSUP_RULE_COLUMN = "Route Resolution"
PASSUP_NO_ROUTE = "no route"
PASSUP_LOADED_RULES = (*DESTINATION_KEPT, PASSUP_NO_ROUTE)
