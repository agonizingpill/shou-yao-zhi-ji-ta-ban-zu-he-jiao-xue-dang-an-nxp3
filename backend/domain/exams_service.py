from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from core.db import transaction
from core.records import get, insert, need, scan
from domain.exams_model import exam_items, exam_model_answers, exam_sheets, exams
from domain.learning import fit_model, holdout, predict
from domain.looms_model import looms
from domain.segments_model import segments

PATTERNS = ('平纹', '斜纹', '缎纹')


def item_key(row):
    return f'Q{row["position"] + 1:02d}'


def _items(conn, code):
    return [dict(row) for row in conn.execute(
        select(exam_items).where(exam_items.c.exam == code).order_by(exam_items.c.position)).mappings()]


def _sheet(conn, code):
    return conn.execute(select(exam_sheets).where(exam_sheets.c.exam == code)).mappings().first()


def _answers(conn, code):
    return {row['code']: dict(row) for row in conn.execute(
        select(exam_model_answers).where(exam_model_answers.c.exam == code)).mappings()}


def list_exams():
    with transaction() as conn:
        output = []
        for exam in scan(conn, exams):
            items = _items(conn, exam['code'])
            answered = len(_answers(conn, exam['code']))
            submitted = _sheet(conn, exam['code']) is not None
            output.append({'code': exam['code'], 'loom': exam['loom'], 'opened_at': exam['opened_at'],
                           'items': len(items), 'model_answered': answered, 'student_submitted': submitted,
                           'ready': submitted and answered == len(items)})
        return output


def open_exam(conn, user, data):
    """开考时一次定下同架考样、对拍答案与模型；考样自此不参训，原档此后变化也不影响本场。"""
    get(conn, looms, data.loom)
    archive = [x for x in scan(conn, segments) if x['loom'] == data.loom and x['checked']]
    need(all(sum(x['pattern'] == kind for x in archive) >= 3 for kind in PATTERNS),
         '同台织架的对拍样段不足，无法开出三类考样')
    exam_part, train = holdout(archive)
    need(all(sum(x['pattern'] == kind for x in exam_part) >= 1 for kind in PATTERNS)
         and all(sum(x['pattern'] == kind for x in train) >= 2 for kind in PATTERNS),
         '分层留出未能覆盖三类纹样且保留训练参考，请先补录同台样段')
    frozen = fit_model(train)
    insert(conn, exams, code=data.code, loom=data.loom, model=frozen,
           opened_at=datetime.now(timezone.utc))
    for position, row in enumerate(exam_part):
        insert(conn, exam_items, exam=data.code, code=row['code'], position=position,
               right_rate=row['right_rate'], left_rate=row['left_rate'], pause=row['pause'],
               answer=row['pattern'])
    return {'code': data.code, 'loom': data.loom, 'items': len(exam_part),
            'model': {'classes': frozen['classes'], 'training_used': len(train)}}


def paper(code):
    """学员考卷：只给频次与编号，不给对拍答案，也不给模型作答。"""
    with transaction() as conn:
        exam = get(conn, exams, code)
        items = _items(conn, code)
        submitted = _sheet(conn, code) is not None
        return {'code': exam['code'], 'loom': exam['loom'], 'submitted': submitted,
                'items': [{'key': item_key(row), 'right_rate': row['right_rate'],
                           'left_rate': row['left_rate'], 'pause': row['pause']} for row in items]}


def answer_pending(code):
    """逐条作答并逐条落库。中断后再次调用只补还没答过的考样，已答的不再重复。"""
    with transaction() as conn:
        exam = get(conn, exams, code)
        items = _items(conn, code)
        answered = set(_answers(conn, code))
    for item in items:
        if item['code'] in answered:
            continue
        guess = predict(exam['model'], item)
        try:
            with transaction() as conn:
                present = conn.scalar(select(exam_model_answers.c.code).where(
                    exam_model_answers.c.exam == code, exam_model_answers.c.code == item['code']))
                if present is None:
                    conn.execute(exam_model_answers.insert().values(
                        exam=code, code=item['code'], label=guess['label'],
                        confidence=guess['confidence']))
        except IntegrityError:
            # 另一个续跑请求恰好同时补上了这一条，视同已答。
            pass
        answered.add(item['code'])
    with transaction() as conn:
        answered = len(_answers(conn, code))
    return {'code': code, 'answered': answered, 'items': len(items),
            'complete': answered == len(items)}


def submit_sheet(conn, user, code, data):
    """开考行锁 + 答卷主键共同保证：两台设备同时交齐时只认先落库的那份。"""
    get(conn, exams, code, lock=True)
    items = _items(conn, code)
    need(len({answer.item for answer in data.answers}) == len(data.answers), '同一考样只能作答一次')
    need({answer.item for answer in data.answers} == {item_key(row) for row in items},
         '答卷须逐条答齐开考时定下的全部考样')
    need(all(answer.label in PATTERNS for answer in data.answers), '须选用三种课堂纹样词表')
    need(_sheet(conn, code) is None, '该考卷已由先交齐的一份答卷确定，本次提交未获准')
    try:
        insert(conn, exam_sheets, exam=code, answers=[answer.model_dump() for answer in data.answers],
               submitted_at=datetime.now(timezone.utc), submitted_by=user['sub'])
    except IntegrityError:
        # 两个设备恰好同帧落库：主键先到者胜出。
        raise HTTPException(409, detail='该考卷已由先交齐的一份答卷确定，本次提交未获准')
    return {'code': code, 'items': len(items), 'accepted': True}


def reveal(code):
    """两边答齐才揭晓；揭晓后逐条对照学员与模型各把哪种纹样认成了哪种。"""
    with transaction() as conn:
        exam = get(conn, exams, code)
        items = _items(conn, code)
        sheet = _sheet(conn, code)
        answers = _answers(conn, code)
    need(sheet is not None, '学员答卷尚未交齐，暂不揭晓')
    need(len(answers) == len(items), '模型尚未答齐全部考样，暂不揭晓')
    student = {row['item']: row['label'] for row in sheet['answers']}
    records = [{'key': item_key(row), 'segment': row['code'], 'answer': row['answer'],
                'student': student[item_key(row)], 'student_ok': student[item_key(row)] == row['answer'],
                'model': answers[row['code']]['label'], 'confidence': answers[row['code']]['confidence'],
                'model_ok': answers[row['code']]['label'] == row['answer']} for row in items]
    return {'code': exam['code'], 'loom': exam['loom'], 'items': len(items),
            'student': {'submitted_by': sheet['submitted_by'],
                        'correct': sum(row['student_ok'] for row in records)},
            'model': {'correct': sum(row['model_ok'] for row in records)}, 'records': records}
