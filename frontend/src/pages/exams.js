import {request} from '../api.js';
import {el} from '../dom.js';
import {dataView, status, titleBlock} from '../widgets.js';
import {PATTERNS_LABEL} from '../store.js';

export const title = '盲测考场';
export const key = 'exams';
export const audience = ['operator', 'reviewer', 'viewer', 'student'];

const detail = '开考时定下同架考样、对拍答案和模型，考样不参训。学员与模型各答一份，两边答齐才揭晓。';

function field(name, label, value) {
  return el('label', {}, el('span', {}, label), el('input', {name, required:'', value:value ?? ''}));
}

function form(id, heading, help, fields, submitLabel, onSubmit) {
  const notice = status('');
  const button = el('button', {type:'submit'}, submitLabel);
  const node = el('form', {class:'action', id}, el('h3', {}, heading), el('p', {}, help),
    el('div', {class:'fields'}, fields), button, notice);
  node.addEventListener('submit', async event => {
    event.preventDefault();
    button.disabled = true;
    notice.className = 'status';
    try {
      notice.textContent = await onSubmit(new FormData(node));
      notice.classList.add('ok');
    } catch (error) {
      notice.textContent = error.message;
      notice.classList.add('error');
    } finally { button.disabled = false; }
  });
  return node;
}

const codeOf = data => String(data.get('code') ?? '').trim();

function openForm(refresh) {
  return form('open_exam', '开考', '从同架已对拍样段中分层留出考样，冻结对拍答案并拟合模型。',
    [field('code', '考卷编号', 'EXAM-01'), field('loom', '织架号', 'LM-EAST')], '开考',
    async data => {
      const result = await request('/exams/open', {code:codeOf(data), loom:String(data.get('loom')).trim()});
      await refresh();
      return `已开考 ${result.code}：${result.items} 条考样，模型训练参考 ${result.model.training_used} 条`;
    });
}

function modelForm(refresh) {
  return form('run_model', '模型作答', '模型逐条作答并落库；中断后再点一次只补还没答过的考样。',
    [field('code', '考卷编号', 'EXAM-01')], '让模型续答',
    async data => {
      const result = await request(`/exams/${encodeURIComponent(codeOf(data))}/run-model`, {});
      await refresh();
      return `模型已作答 ${result.answered}/${result.items}${result.complete ? '，已答齐' : '，可再次续跑'}`;
    });
}

function revealPanel(refresh) {
  const notice = status('');
  const input = field('code', '考卷编号', 'EXAM-01');
  const button = el('button', {type:'button'}, '揭晓本场');
  const result = el('div', {});
  button.addEventListener('click', async () => {
    button.disabled = true;
    notice.className = 'status';
    result.replaceChildren();
    try {
      const output = await request(`/exams/${encodeURIComponent(String(input.querySelector('input').value).trim())}/reveal`);
      notice.textContent = `学员答对 ${output.student.correct}/${output.items} · 模型答对 ${output.model.correct}/${output.items}`;
      notice.classList.add('ok');
      const head = ['考样', '对拍答案', '学员认成', '模型认成', '模型概率', '学员对', '模型对'];
      const body = output.records.map(row => el('tr', {},
        el('td', {}, row.key), el('td', {}, row.answer), el('td', {}, row.student),
        el('td', {}, row.model), el('td', {}, row.confidence),
        el('td', {}, row.student_ok ? '是' : '否'), el('td', {}, row.model_ok ? '是' : '否')));
      result.append(el('div', {class:'scroll'}, el('table', {},
        el('thead', {}, el('tr', {}, head.map(label => el('th', {}, label)))),
        el('tbody', {}, body))));
      await refresh();
    } catch (error) {
      notice.textContent = error.message;
      notice.classList.add('error');
    } finally { button.disabled = false; }
  });
  return el('div', {class:'action'},
    el('h3', {}, '揭晓'), el('p', {}, '学员与模型两边答齐后，逐条对照各自把哪种纹样认成了哪种。'),
    el('div', {class:'fields'}, input), button, notice, result);
}

function studentPanel(refresh) {
  const notice = status('');
  const input = field('code', '考卷编号', 'EXAM-01');
  const openButton = el('button', {type:'button'}, '取出考卷');
  const body = el('div', {});
  openButton.addEventListener('click', async () => {
    body.replaceChildren();
    try {
      const code = String(input.querySelector('input').value).trim();
      const paper = await request(`/exams/${encodeURIComponent(code)}/paper`);
      if (paper.submitted) {
        notice.textContent = '本场答卷已交齐，等待两边答齐后揭晓。';
        notice.className = 'status ok';
        return;
      }
      const selects = paper.items.map(item => el('label', {},
        el('span', {}, `${item.key} · 右 ${item.right_rate} · 左 ${item.left_rate} · 停 ${item.pause}s`),
        el('select', {name:item.key}, el('option', {value:''}, '请选纹样'),
          PATTERNS_LABEL.map(label => el('option', {value:label}, label)))));
      const submit = el('button', {type:'submit'}, '交齐答卷');
      const sheet = el('form', {class:'action', id:'submit_sheet'},
        el('h3', {}, '学员答卷'), el('p', {}, '逐条选定纹样后一次交齐；两台设备同时提交只认先交齐的一份。'),
        el('div', {class:'fields'}, selects), submit, notice);
      sheet.addEventListener('submit', async event => {
        event.preventDefault();
        submit.disabled = true;
        notice.className = 'status';
        try {
          const answers = paper.items.map(item =>
            ({item:item.key, label:sheet.querySelector(`select[name="${item.key}"]`).value}));
          if (answers.some(answer => !answer.label)) throw new Error('还有考样未选纹样');
          const output = await request(`/exams/${encodeURIComponent(code)}/submit-sheet`, {answers});
          notice.textContent = `答卷已交齐：${output.items} 条考样`;
          notice.classList.add('ok');
          await refresh();
        } catch (error) {
          notice.textContent = error.message;
          notice.classList.add('error');
        } finally { submit.disabled = false; }
      });
      body.append(sheet);
    } catch (error) {
      notice.textContent = error.message;
      notice.className = 'status error';
    }
  });
  return el('section', {class:'action'},
    el('h3', {}, '学员作答'), el('p', {}, '考卷只给频次与编号，不含对拍答案，也不含模型作答。'),
    el('div', {class:'fields'}, input), openButton, notice, body);
}

export async function render(root, role) {
  const panel = el('section', {class:'ledger', 'aria-label':'考场一览'});
  const refresh = async () => {
    try {
      const rows = await request('/exams');
      panel.replaceChildren(el('h2', {}, '考场一览'),
        dataView(rows, [{name:'code', label:'考卷编号'}, {name:'loom', label:'织架'},
          {name:'items', label:'考样数'}, {name:'model_answered', label:'模型已答'},
          {name:'student_submitted', label:'学员已交'}, {name:'ready', label:'可揭晓'}], 'table'));
    } catch (error) { panel.replaceChildren(status(error.message, 'error')); }
  };
  const actions = [];
  if (['operator', 'reviewer'].includes(role)) actions.push(openForm(refresh), modelForm(refresh));
  if (['operator', 'reviewer', 'viewer'].includes(role)) actions.push(revealPanel(refresh));
  if (role === 'student') actions.push(studentPanel(refresh));
  root.replaceChildren(titleBlock('盲测考场', title, detail),
    el('div', {class:'work stack'}, panel,
      actions.length ? el('div', {class:'actions'}, actions) : null));
  await refresh();
}
