"""
KCC Member module - membership registry for parental consent verification.

Used to verify KCC member numbers during student registration (VPC workflow).
"""
from flask import Blueprint

kcc_member_bp = Blueprint('kcc_member', __name__, url_prefix='/kcc-member')
