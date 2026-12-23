"""Model registry — import every model so relationships resolve at mapper time."""
from app.models.identity import Company, Authority, User, ROLES
from app.models.catalogue import Substance, LicenceSubstance
from app.models.licensing import Licence, Quota, Renewal
from app.models.inventory import Batch, Transaction, StockLedger
from app.models.compliance import (Flag, Notification, Inspection, AuditLog,
                                   ReportExport, AlertFlag, RuleResult, Outbox)
from app.models.whatsapp import WhatsappContact
from app.models.settings import Settings

__all__ = ["Company", "Authority", "User", "ROLES", "Substance", "LicenceSubstance",
           "Licence", "Quota", "Renewal", "Batch", "Transaction", "StockLedger",
           "Flag", "Notification", "Inspection", "AuditLog", "ReportExport",
           "WhatsappContact", "AlertFlag", "RuleResult", "Outbox", "Settings"]
