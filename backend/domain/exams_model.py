from sqlalchemy import Column, DateTime, Float, ForeignKey, ForeignKeyConstraint, Integer, JSON, String, Table

from core.db import metadata


exams = Table('exams', metadata,
    Column('code', String(64), primary_key=True),
    Column('loom', String(160), ForeignKey('looms.code'), nullable=False),
    Column('model', JSON, nullable=False),
    Column('opened_at', DateTime, nullable=False),
)

# 开考时从原档拆出的考样：频次与对拍答案一起冻结，此后不再随原档变化。
exam_items = Table('exam_items', metadata,
    Column('exam', String(64), ForeignKey('exams.code'), primary_key=True),
    Column('code', String(64), primary_key=True),
    Column('position', Integer, nullable=False),
    Column('right_rate', Float, nullable=False),
    Column('left_rate', Float, nullable=False),
    Column('pause', Float, nullable=False),
    Column('answer', String(160), nullable=False),
)

# 模型作答逐条落库，中断后续跑只补未答考样。
exam_model_answers = Table('exam_model_answers', metadata,
    Column('exam', String(64), primary_key=True),
    Column('code', String(64), primary_key=True),
    Column('label', String(160), nullable=False),
    Column('confidence', Float, nullable=False),
    ForeignKeyConstraint(['exam', 'code'], ['exam_items.exam', 'exam_items.code']),
)

# 一份考卷只收一份学员答卷，主键与开考行锁共同保证先交齐者获准。
exam_sheets = Table('exam_sheets', metadata,
    Column('exam', String(64), ForeignKey('exams.code'), primary_key=True),
    Column('answers', JSON, nullable=False),
    Column('submitted_at', DateTime, nullable=False),
    Column('submitted_by', String(100), nullable=False),
)
