import numpy as np
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

def vectors(rows):
    return [[r['right_rate'],r['left_rate'],r['pause']] for r in rows]

def fit_model(rows):
    """拟合一次判别轴并把全部系数摊平成可存库的纯数据，之后不再依赖原档。"""
    scaler = StandardScaler().fit(vectors(rows))
    model = LinearDiscriminantAnalysis(n_components=2)
    model.fit(scaler.transform(vectors(rows)), [r['pattern'] for r in rows])
    return {'classes': [str(c) for c in model.classes_],
            'mean': scaler.mean_.tolist(), 'scale': scaler.scale_.tolist(),
            'coef': model.coef_.tolist(), 'intercept': model.intercept_.tolist()}


def predict(frozen, row):
    """用冻住的系数给单个考样作答，softmax 与 LDA.predict_proba 同值。"""
    query = (np.array(vectors([row])) - np.array(frozen['mean'])) / np.array(frozen['scale'])
    scores = query @ np.array(frozen['coef']).T + np.array(frozen['intercept'])
    scores = np.exp(scores - scores.max(axis=1, keepdims=True))
    scores = scores / scores.sum(axis=1, keepdims=True)
    index = int(np.argmax(scores[0]))
    return {'label': frozen['classes'][index], 'confidence': round(float(scores[0][index]), 4)}


def holdout(rows):
    """按纹样分层留出 1/3 作考样，其余留作训练参考。固定种子，开考前定下。"""
    train, exam_part = train_test_split(rows, test_size=1/3, random_state=24,
                                        stratify=[r['pattern'] for r in rows])
    return sorted(exam_part, key=lambda r: r['code']), sorted(train, key=lambda r: r['code'])


def calculate(data):
    candidates=data['archive']
    x_train,x_hold=train_test_split(candidates,test_size=1/3,random_state=24,
                                  stratify=[r['pattern'] for r in candidates])
    scaler=StandardScaler().fit(vectors(x_train))
    model=LinearDiscriminantAnalysis(n_components=2)
    model.fit(scaler.transform(vectors(x_train)),[r['pattern'] for r in x_train])
    query=scaler.transform(vectors([data['target']]))
    scores=model.predict_proba(query)[0]
    return {'label':str(model.classes_[np.argmax(scores)]),'confidence':round(float(max(scores)),4),
            'coordinates':model.transform(query)[0].round(4).tolist(),
            'holdout_accuracy':round(float(model.score(scaler.transform(vectors(x_hold)),
                                          [r['pattern'] for r in x_hold])),4),'held_out':len(x_hold)}
