from fastapi import APIRouter, Depends

from core.audit import record
from core.auth import actor, allow
from core.db import transaction
from core.roles import READ
from domain import exams_service as service
from domain.exams_schemas import OpenExam, SubmitSheet

router = APIRouter()

@router.get('/exams')
def list_exams(user=Depends(actor)):
    allow(user, READ + ('student',))
    return service.list_exams()


@router.post('/exams/open')
def open_exam(data: OpenExam, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.open_exam(conn, user, data)
        record(conn, user, 'exams.open')
        return output


@router.get('/exams/{code}/paper')
def paper(code: str, user=Depends(actor)):
    allow(user, READ + ('student',))
    return service.paper(code)


@router.post('/exams/{code}/run-model')
def run_model(code: str, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    output = service.answer_pending(code)
    with transaction() as conn:
        record(conn, user, 'exams.run_model')
    return output


@router.post('/exams/{code}/submit-sheet')
def submit_sheet(code: str, data: SubmitSheet, user=Depends(actor)):
    allow(user, ('student',))
    with transaction() as conn:
        output = service.submit_sheet(conn, user, code, data)
        record(conn, user, 'exams.submit_sheet')
        return output


@router.get('/exams/{code}/reveal')
def reveal(code: str, user=Depends(actor)):
    allow(user, READ)
    return service.reveal(code)
