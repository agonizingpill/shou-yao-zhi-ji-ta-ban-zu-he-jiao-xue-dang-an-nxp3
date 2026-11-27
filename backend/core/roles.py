from enum import StrEnum

class Role(StrEnum):
    OPERATOR = 'operator'
    REVIEWER = 'reviewer'
    VIEWER = 'viewer'
    STUDENT = 'student'

WRITE = (Role.OPERATOR, Role.REVIEWER)
REVIEW = (Role.REVIEWER,)
READ = (Role.OPERATOR, Role.REVIEWER, Role.VIEWER)
