<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick, watch } from 'vue'
import MarkdownIt from 'markdown-it'
import Icon from './components/Icon.vue'
import WeekCalendar from './components/WeekCalendar.vue'
import { addDays, calendarDate, dayKey, startOfDay, weekStart, listDate } from './dates'
import CalendarView from './components/CalendarView.vue'
import Dropdown from './components/Dropdown.vue'
import EmptyState from './components/EmptyState.vue'
import FilterBar from './components/FilterBar.vue'
import TaskPopup from './components/TaskPopup.vue'
import { VueDatePicker as DatePicker } from '@vuepic/vue-datepicker'
import '@vuepic/vue-datepicker/dist/main.css'

const API = 'http://localhost:8000'
const md = new MarkdownIt({ breaks: true, linkify: true })

/** 去掉 UTF-8 BOM，避免首行「# 标题」无法被 Markdown 识别为标题 */
function renderMd(text) {
  return md.render(String(text || '').replace(/^\uFEFF/, ''))
}
const tasks = ref([])
const newTitle = ref('')
const newPriority = ref('P1')
const loading = ref(false)
const error = ref('')

const views = { list: '任务列表', calendar: '日历', report: '报告' }
const view = ref('list')
function selectView(key) {
  if (view.value === key) return
  view.value = key
  if (key === 'report') loadReport()
}
// 周分页：当前浏览的周（任意一天代表该周，默认本周）
const weekCursor = ref(new Date())
// 筛选
const filterKeyword = ref('')
const filterPriorities = ref([]) // 空 = 全部
const filterStatuses = ref([]) // 空 = 全部
const filterDdl = ref('all') // all | has | none | today | overdue
// 日历点击任务弹窗
const calendarPopupTask = ref(null)

// ---- 周目标 ----
const weeklyGoal = ref(null) // { week, text } 或 null（本周未设置）
const editingGoal = ref(false)
const goalDraft = ref('')
const goalInput = ref(null)

const goalError = ref('')
async function loadWeeklyGoal() {
  goalError.value = ''
  try {
    const res = await fetch(`${API}/weekly-goal`)
    if (!res.ok) throw new Error()
    weeklyGoal.value = await res.json()
  } catch {
    goalError.value = '暂时无法读取本周目标'
  }
}

async function startEditGoal() {
  goalDraft.value = weeklyGoal.value?.text || ''
  editingGoal.value = true
  await nextTick()
  goalInput.value?.focus()
}

function onGoalViewClick(e) {
  // 点链接只跳转，不进入编辑
  if (e.target.closest('a')) return
  startEditGoal()
}

async function saveGoal() {
  const text = goalDraft.value.trim()
  if (!editingGoal.value) return
  editingGoal.value = false
  if (!text || text === weeklyGoal.value?.text) return
  try {
    const res = await fetch(`${API}/weekly-goal`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    })
    if (!res.ok) throw new Error()
    weeklyGoal.value = await res.json()
    goalError.value = ''
  } catch {
    goalError.value = '保存失败，请重新保存'
    editingGoal.value = true
  }
}

// ---- 报告 ----
const reportType = ref('day') // day | week | month
const reportCursor = ref(new Date())
const reportContent = ref('')
const reportEditing = ref(false)
const reportDraft = ref('')
const reportLoading = ref(false)
const reportError = ref('')
const reportCopied = ref(false)
const reportTextarea = ref(null)
const showReportTasks = ref(false)
const expandedReportTaskIds = ref(new Set())

function toggleReportTask(id) {
  const next = new Set(expandedReportTaskIds.value)
  next.has(id) ? next.delete(id) : next.add(id)
  expandedReportTaskIds.value = next
}

function reportRange() {
  const d = reportCursor.value
  if (reportType.value === 'day') {
    return { start: d, end: d, label: `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日` }
  }
  if (reportType.value === 'week') {
    const start = weekStart(d)
    const end = addDays(start, 6)
    return { start, end, label: `${start.getMonth() + 1}月${start.getDate()}日 – ${end.getMonth() + 1}月${end.getDate()}日` }
  }
  const start = new Date(d.getFullYear(), d.getMonth(), 1)
  const end = new Date(d.getFullYear(), d.getMonth() + 1, 0)
  return { start, end, label: `${d.getFullYear()}年${d.getMonth() + 1}月` }
}

function endOfDay(d) {
  const x = new Date(d)
  x.setHours(23, 59, 59, 999)
  return x
}

function reportFilename() {
  const { end } = reportRange()
  return `report-${dayKey(end)}-${reportType.value}.md`
}

// 摘要：口径与 CLI 一致（已完成 = completedAt 落在区间，待办 = ddl 落在区间且未完成）。
const reportSummary = computed(() => {
  const { start, end } = reportRange()
  const s = startOfDay(start).getTime()
  const e = endOfDay(end).getTime()
  const completed = tasks.value.filter((t) => {
    if (!t.completedAt) return false
    const ms = new Date(t.completedAt).getTime()
    return ms >= s && ms <= e
  })
  const open = tasks.value.filter((t) => {
    if (t.status === 'done' || !t.ddl) return false
    const ms = new Date(t.ddl).getTime()
    return ms >= s && ms <= e
  })
  const all = completed.concat(open)
  const pri = { P0: 0, P1: 0, P2: 0 }
  const status = { todo: 0, doing: 0, done: 0, blocked: 0 }
  all.forEach((t) => {
    if (t.priority in pri) pri[t.priority]++
    if (t.status in status) status[t.status]++
  })
  const total = all.length
  const pct = total ? Math.round((completed.length / total) * 100) : 0
  return { total, completed: completed.length, open: open.length, pct, pri, status, completedTasks: completed, openTasks: open }
})

// 报告区间内的全部任务（已完成 + 待办），用于「详细任务」展开列表。
const allReportTasks = computed(() => {
  return reportSummary.value.completedTasks.concat(reportSummary.value.openTasks)
})

// 逾期完成：ddl 早于完成时间（今天完成，但 ddl 已在之前）。
function isOverdueDone(t) {
  if (!t.completedAt || !t.ddl) return false
  return new Date(t.ddl).getTime() < new Date(t.completedAt).getTime()
}

// 任务归属日期 key（已完成 = completedAt，待办 = ddl）。
function taskDayKey(t) {
  const iso = calendarDate(t)
  return iso ? dayKey(new Date(iso)) : null
}

// 详细任务按归属日期分组。
const reportTaskDays = computed(() => {
  const map = {}
  for (const t of allReportTasks.value) {
    const key = taskDayKey(t)
    if (!key) continue
    ;(map[key] ||= []).push(t)
  }
  return map
})

// 月内的周列表（一页一周）。
const monthWeeks = computed(() => {
  const d = reportCursor.value
  const start = new Date(d.getFullYear(), d.getMonth(), 1)
  const end = new Date(d.getFullYear(), d.getMonth() + 1, 0)
  const weeks = []
  let cur = weekStart(start)
  while (cur <= end) {
    weeks.push({ start: cur, end: addDays(cur, 6) })
    cur = addDays(cur, 7)
  }
  return weeks
})

// 月视图当前查看的周索引（分页）。
const monthWeekIndex = ref(0)

// 报告详细任务的展示分组：日=当天、周=按天 7 组、月=按周分页（一页一周）。
const reportGroupedTasks = computed(() => {
  const type = reportType.value
  if (type === 'day') {
    const key = dayKey(reportCursor.value)
    return [{ key, label: '', tasks: reportTaskDays.value[key] || [] }]
  }
  if (type === 'week') {
    const start = weekStart(reportCursor.value)
    return Array.from({ length: 7 }, (_, i) => {
      const d = addDays(start, i)
      const key = dayKey(d)
      return { key, label: `${weekdayName(d)} ${d.getMonth() + 1}月${d.getDate()}日`, tasks: reportTaskDays.value[key] || [] }
    })
  }
  // month：当前周
  const week = monthWeeks.value[monthWeekIndex.value]
  if (!week) return []
  return Array.from({ length: 7 }, (_, i) => {
    const d = addDays(week.start, i)
    const key = dayKey(d)
    return { key, label: `${weekdayName(d)} ${d.getMonth() + 1}月${d.getDate()}日`, tasks: reportTaskDays.value[key] || [] }
  })
})

// 饼图配色：复用项目已有的优先级 / 状态语义色。
const PRI_COLORS = { P0: '#ec5967', P1: '#f3a23a', P2: '#628df0' }
const STATUS_COLORS = { todo: '#9daac0', doing: '#396ced', done: '#1bb584', blocked: '#ec5967' }

function pieGradient(counts, colors) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  if (!total) return { background: 'conic-gradient(#e7edf6 0 100%)' }
  let acc = 0
  const stops = []
  for (const [key, val] of Object.entries(counts)) {
    if (!val) continue
    const start = acc
    acc += (val / total) * 100
    stops.push(`${colors[key]} ${start}% ${acc}%`)
  }
  return { background: `conic-gradient(${stops.join(', ')})` }
}

const priorityPie = computed(() => pieGradient(reportSummary.value.pri, PRI_COLORS))
const statusPie = computed(() => pieGradient(reportSummary.value.status, STATUS_COLORS))

async function loadReport() {
  reportLoading.value = true
  reportError.value = ''
  reportEditing.value = false
  try {
    const res = await fetch(`${API}/reports/read?name=${encodeURIComponent(reportFilename())}`)
    if (res.status === 404) {
      reportContent.value = ''
      return
    }
    if (!res.ok) throw new Error(res.status)
    const data = await res.json()
    reportContent.value = data.content
  } catch (e) {
    reportError.value = '读取报告失败：' + e.message
  } finally {
    reportLoading.value = false
  }
}

async function startEditReport() {
  reportDraft.value = reportContent.value || ''
  reportEditing.value = true
  await nextTick()
  reportTextarea.value?.focus()
}

async function saveReport() {
  const content = reportDraft.value
  try {
    const res = await fetch(`${API}/reports/write?name=${encodeURIComponent(reportFilename())}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content }),
    })
    if (!res.ok) throw new Error(res.status)
    reportError.value = ''
    reportContent.value = content
    reportEditing.value = false
  } catch (e) {
    reportError.value = '保存失败：' + e.message
  }
}

function cancelReport() {
  reportError.value = ''
  reportEditing.value = false
}

async function copyReport() {
  const text = reportEditing.value ? reportDraft.value : reportContent.value
  try {
    await navigator.clipboard.writeText(text)
    reportCopied.value = true
    setTimeout(() => { reportCopied.value = false }, 1500)
  } catch (e) {
    reportError.value = '复制失败：' + e.message
  }
}

function moveReport(dir) {
  const d = new Date(reportCursor.value)
  if (reportType.value === 'day') d.setDate(d.getDate() + dir)
  else if (reportType.value === 'week') d.setDate(d.getDate() + dir * 7)
  else d.setMonth(d.getMonth() + dir, 1)
  reportCursor.value = d
}

function goReportToday() {
  reportCursor.value = new Date()
}

function onReportDateChange(val) {
  const d = Array.isArray(val) ? val[0] : val
  if (d) reportCursor.value = new Date(d)
}

function switchReportType(type) {
  reportType.value = type
  reportCursor.value = new Date()
  monthWeekIndex.value = 0
}

function moveMonthWeek(dir) {
  const max = monthWeeks.value.length - 1
  monthWeekIndex.value = Math.min(max, Math.max(0, monthWeekIndex.value + dir))
}

watch([reportType, reportCursor], () => {
  monthWeekIndex.value = 0
  loadReport()
})

// 展开的卡片 id 集合，支持多张同时展开。
const expanded = ref(new Set())
// 正在编辑备注的任务 id。
const editingNoteId = ref(null)
const noteDraft = ref('')
// 正在编辑标题的任务 id。
const editingTitleId = ref(null)
const titleDraft = ref('')

const PRIORITY_OPTIONS = [
  { value: 'P0', label: 'P0' },
  { value: 'P1', label: 'P1' },
  { value: 'P2', label: 'P2' },
]
const STATUSES = [
  { value: 'todo', label: '未开始' },
  { value: 'doing', label: '进行中' },
  { value: 'done', label: '已完成' },
  { value: 'blocked', label: '受阻' },
]

function statusLabel(v) {
  return STATUSES.find((s) => s.value === v)?.label || v
}

// 问候语
const greeting = computed(() => {
  const h = new Date().getHours()
  return h < 12 ? '早安' : h < 18 ? '下午好' : '晚上好'
})

// 「今天」页头
const WEEKDAYS_CN = ['日', '一', '二', '三', '四', '五', '六']
const today = computed(() => {
  const d = new Date()
  return {
    monthDay: `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`,
    weekday: `星期${WEEKDAYS_CN[d.getDay()]}`,
  }
})

function todayEnd() {
  const d = new Date()
  d.setHours(23, 59, 59, 999)
  return d.getTime()
}

function matchDdlFilter(t) {
  const f = filterDdl.value
  if (f === 'all') return true
  const has = !!t.ddl
  if (f === 'has') return has
  if (f === 'none') return !has
  if (!has) return false
  const ddl = new Date(t.ddl).getTime()
  const now = Date.now()
  if (f === 'overdue') return ddl < now && t.status !== 'done'
  if (f === 'today') {
    const start = new Date()
    start.setHours(0, 0, 0, 0)
    return ddl >= start.getTime() && ddl <= todayEnd()
  }
  return true
}

// ---- 周分页 + 按任务日期分组 ----

// 当前周 7 天（周一到周日）。
const weekDays = computed(() => {
  const start = weekStart(weekCursor.value)
  return Array.from({ length: 7 }, (_, i) => addDays(start, i))
})

const weekTitle = computed(() => {
  const a = weekDays.value[0]
  const b = weekDays.value[6]
  const showYear = a.getFullYear() !== new Date().getFullYear() || a.getFullYear() !== b.getFullYear()
  const fmt = (d, year) => (year ? d.getFullYear() + '年' : '') + (d.getMonth() + 1) + '月' + d.getDate() + '日'
  return fmt(a, showYear) + ' – ' + fmt(b, a.getFullYear() !== b.getFullYear())
})

const isCurrentWeek = computed(() => weekDays.value.some(isToday))
const taskCount = computed(() => groupedByDay.value.reduce((sum, day) => sum + day.tasks.length, 0))
const latestTaskDate = computed(() => {
  let last = 0
  for (const task of tasks.value) {
    const timestamp = Date.parse(listDate(task))
    if (timestamp > last) last = timestamp
  }
  return last ? new Date(last) : null
})

function moveWeek(dir) {
  const d = new Date(weekCursor.value)
  d.setDate(d.getDate() + dir * 7)
  weekCursor.value = d
}

function goThisWeek() {
  weekCursor.value = new Date()
}

// 星期名（复用 WEEKDAYS_CN，getDay 0=周日）。
function weekdayName(d) {
  return '周' + WEEKDAYS_CN[d.getDay()]
}

function isToday(d) {
  return dayKey(d) === dayKey(new Date())
}

// 筛选后的任务（不含周分组，分组在下方按任务日期归入当前周）。
const filteredTasks = computed(() => {
  return tasks.value.filter((t) => {
    if (filterKeyword.value && !t.title.toLowerCase().includes(filterKeyword.value.toLowerCase())) return false
    if (filterPriorities.value.length && !filterPriorities.value.includes(t.priority)) return false
    if (filterStatuses.value.length && !filterStatuses.value.includes(t.status)) return false
    if (!matchDdlFilter(t)) return false
    return true
  })
})

// 按任务日期分组到当前周；只展示有任务的天（空天不占位）。
const groupedByDay = computed(() => {
  const buckets = weekDays.value.map((d) => ({ date: d, key: dayKey(d), tasks: [] })).reverse()
  const index = {}
  buckets.forEach((b, i) => { index[b.key] = i })
  for (const t of filteredTasks.value) {
    const key = dayKey(new Date(listDate(t) || 0))
    if (key in index) buckets[index[key]].tasks.push(t)
  }
  for (const b of buckets) {
    b.tasks.sort((a, c) => Date.parse(listDate(c)) - Date.parse(listDate(a)))
  }
  return buckets.filter((b) => b.tasks.length > 0)
})

const hasActiveFilters = computed(() => {
  return (
    filterKeyword.value ||
    filterPriorities.value.length > 0 ||
    filterStatuses.value.length > 0 ||
    filterDdl.value !== 'all'
  )
})

function clearFilters() {
  filterKeyword.value = ''
  filterPriorities.value = []
  filterStatuses.value = []
  filterDdl.value = 'all'
}

function showTaskFromCalendar(task) {
  calendarPopupTask.value = task
}

async function savePopupTask(fields) {
  if (!calendarPopupTask.value) return
  await patchTaskOptimistic(calendarPopupTask.value, fields)
  calendarPopupTask.value = null
}

// 保存状态但不关闭弹窗（「标记完成」用）。
async function savePopupStatus(fields) {
  if (!calendarPopupTask.value) return
  await patchTaskOptimistic(calendarPopupTask.value, fields)
}

async function removePopupTask() {
  if (!calendarPopupTask.value) return
  await removeTask(calendarPopupTask.value)
  calendarPopupTask.value = null
}

// ---- 撤销/重做 ----
const undoStack = ref([])
const redoStack = ref([])
const HISTORY_LIMIT = 50

function snapshot() {
  return JSON.parse(JSON.stringify(tasks.value))
}

function pushUndo() {
  undoStack.value.push(snapshot())
  if (undoStack.value.length > HISTORY_LIMIT) undoStack.value.shift()
  redoStack.value = []
}

let captureRevision = null
async function applySnapshot(snap) {
  const response = await fetch(`${API}/tasks`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', 'X-Capture-Revision': captureRevision || '0' },
    body: JSON.stringify(snap),
  })
  if (response.status === 409) {
    alert('已收到新的完成任务，旧的撤销记录已失效。')
  }
  await loadTasks()
}

async function undo() {
  if (!undoStack.value.length) return
  redoStack.value.push(snapshot())
  const snap = undoStack.value.pop()
  await applySnapshot(snap)
}

async function redo() {
  if (!redoStack.value.length) return
  undoStack.value.push(snapshot())
  const snap = redoStack.value.pop()
  await applySnapshot(snap)
}

let requestId = 0
async function loadTasks(refresh = false) {
  const id = ++requestId
  error.value = ''
  // 已有数据时静默刷新：不置 loading，避免列表被 EmptyState 卸载、重挂载后滚动回顶部。
  if (!refresh && !tasks.value.length) loading.value = true
  try {
    const res = await fetch(`${API}/tasks`)
    if (!res.ok) throw new Error()
    const revision = res.headers.get('X-Capture-Revision') || '0'
    const loaded = await res.json()
    if (id !== requestId) return
    if (refresh && revision === captureRevision) return
    if (captureRevision !== null && captureRevision !== revision) {
      undoStack.value = []
      redoStack.value = []
    }
    captureRevision = revision
    tasks.value = loaded
  } catch (e) {
    if (!refresh && id === requestId) error.value = '加载失败，请确认后端已启动（uvicorn main:app）。'
  } finally {
    if (id === requestId) loading.value = false
  }
}

const adding = ref(false)
const addError = ref('')
async function addTask() {
  const title = newTitle.value.trim()
  if (!title || adding.value || loading.value || error.value) return
  adding.value = true
  addError.value = ''
  try {
    const res = await fetch(`${API}/tasks`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, priority: newPriority.value, status: 'todo' }),
    })
    if (!res.ok) throw new Error()
    pushUndo()
    newTitle.value = ''
    newPriority.value = 'P1'
    goThisWeek()
    clearFilters()
    await loadTasks()
  } catch {
    addError.value = '添加失败，请检查本地服务后重试。'
  } finally {
    adding.value = false
  }
}

async function patchTask(task, fields) {
  pushUndo()
  await fetch(`${API}/tasks/${task.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(fields),
  })
  await loadTasks()
}

// 乐观更新：先改本地再保存，不重新加载 tasks，避免弹窗/选择器被重绘关闭。
async function patchTaskOptimistic(task, fields) {
  pushUndo()
  Object.assign(task, fields)
  const res = await fetch(`${API}/tasks/${task.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(fields),
  })
  if (res.ok && fields.status) {
    const saved = await res.json()
    if (task.status === saved.status) task.completedAt = saved.completedAt
  }
}

async function toggleTaskDone(task) {
  if (task.status === 'done' && !confirm('确定把该任务改回「未完成」吗？完成时间将被清除。')) return
  const next = task.status === 'done' ? 'todo' : 'done'
  await patchTask(task, { status: next })
}

// 状态下拉切换：从「已完成」改走时弹窗确认（与绿勾、弹窗行为一致）。
function changeStatus(task, status) {
  if (task.status === 'done' && status !== 'done' && !confirm('确定把该任务改回「未完成」吗？完成时间将被清除。')) return
  patchTask(task, { status })
}

async function removeTask(task) {
  if (!confirm(`删除任务「${task.title}」？`)) return
  pushUndo()
  await fetch(`${API}/tasks/${task.id}`, { method: 'DELETE' })
  await loadTasks()
}

function toggleExpand(id) {
  const next = new Set(expanded.value)
  next.has(id) ? next.delete(id) : next.add(id)
  expanded.value = next
}

// ---- 子任务 ----
function progress(t) {
  const subs = t.subtasks || []
  const done = subs.filter((s) => s.done).length
  return { done, total: subs.length, pct: subs.length ? Math.round((done / subs.length) * 100) : 0 }
}

async function addSubtask(task) {
  const title = task._newSub?.trim()
  if (!title) return
  const subs = [...(task.subtasks || []), { id: `s-${Date.now()}`, title, done: false }]
  await patchTask(task, { subtasks: subs })
  task._newSub = ''
}

async function toggleSubtask(task, sub) {
  const subs = (task.subtasks || []).map((s) =>
    s.id === sub.id ? { ...s, done: !s.done } : s,
  )
  await patchTask(task, { subtasks: subs })
}

async function removeSubtask(task, sub) {
  const subs = (task.subtasks || []).filter((s) => s.id !== sub.id)
  await patchTask(task, { subtasks: subs })
}

// ---- 备注 ----
function startEditNote(task) {
  editingNoteId.value = task.id
  noteDraft.value = task.note || ''
}

async function saveNote(task) {
  await patchTask(task, { note: noteDraft.value })
  editingNoteId.value = null
}

function cancelNote() {
  editingNoteId.value = null
}

// ---- 标题编辑 ----
const vFocus = { mounted: el => el.focus() }
function startEditTitle(task) {
  editingTitleId.value = task.id
  titleDraft.value = task.title
}

async function saveTitle(task) {
  if (editingTitleId.value !== task.id) return
  const title = titleDraft.value.trim()
  editingTitleId.value = null
  if (title && title !== task.title) {
    await patchTask(task, { title })
  }
}

// ---- DDL 编辑 ----
function fmtDdl(ddl) {
  if (!ddl) return ''
  const d = new Date(ddl)
  const md = `${d.getMonth() + 1}月${d.getDate()}日`
  const hasTime = d.getHours() !== 0 || d.getMinutes() !== 0
  return hasTime
    ? `${md} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
    : md
}

function fmtCompletedAt(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}月${d.getDate()}日 ${p(d.getHours())}:${p(d.getMinutes())}`
}

function ddlClass(ddl, status) {
  if (!ddl || status === 'done') return ''
  const t = new Date(ddl).getTime()
  const now = Date.now()
  if (t < now) return 'overdue'
  const start = new Date()
  start.setHours(0, 0, 0, 0)
  if (t >= start.getTime() && t <= todayEnd()) return 'today'
  return ''
}

function ddlText(ddl, status) {
  if (!ddl) return '无截止'
  const cls = ddlClass(ddl, status)
  const base = fmtDdl(ddl)
  if (cls === 'today') return base.replace(/^\d+月\d+日/, '今天')
  if (cls === 'overdue') return `已逾期 ${base}`
  return base
}

function toISO(d) {
  if (!d) return null
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:00`
}

// 用于延后保存截止时间，避免点击时间上下箭头时列表重绘导致 DatePicker 弹窗关闭。
const ddlSaveTimers = new Map()

async function saveDdlToBackend(task, iso) {
  // 调用方需先执行 pushUndo()。此函数不重新加载 tasks，避免 DatePicker 弹窗被重绘关闭。
  await fetch(`${API}/tasks/${task.id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ddl: iso }),
  })
}

function onDdlChange(task, val) {
  const d = Array.isArray(val) ? val[0] : val
  const iso = toISO(d)
  pushUndo()
  task.ddl = iso
  if (ddlSaveTimers.has(task.id)) clearTimeout(ddlSaveTimers.get(task.id))
  ddlSaveTimers.set(
    task.id,
    setTimeout(() => {
      saveDdlToBackend(task, iso)
      ddlSaveTimers.delete(task.id)
    }, 500),
  )
}

const newTaskInput = ref(null)
function focusNewTask() {
  newTaskInput.value?.focus()
}

// 只在没有编辑草稿时接收其他客户端记入的任务。
let refreshTimer
function refreshCompleted() {
  if (document.hidden || loading.value || adding.value || editingTitleId.value || editingNoteId.value ||
      calendarPopupTask.value || ddlSaveTimers.size || tasks.value.some(t => t._newSub)) return
  loadTasks(true)
}
onMounted(() => {
  loadTasks()
  loadWeeklyGoal()
  refreshTimer = setInterval(refreshCompleted, 30000)
  document.addEventListener('visibilitychange', refreshCompleted)
  window.addEventListener('focus', refreshCompleted)
})
onBeforeUnmount(() => {
  clearInterval(refreshTimer)
  document.removeEventListener('visibilitychange', refreshCompleted)
  window.removeEventListener('focus', refreshCompleted)
})
</script>

<template>
  <header class="site-header">
    <div class="shell topbar">
      <div class="brand"><img src="./art/mark.svg" width="35" height="35" alt="" />清晨清单</div>
      <nav class="view-tabs" aria-label="主导航">
        <button v-for="(label, key) in views" :key="key"
          :aria-current="view === key ? 'page' : undefined"
          @click="selectView(key)">
          <Icon :name="key" :size="19" />{{ label }}
        </button>
      </nav>
      <div class="undo-bar">
        <button :disabled="!undoStack.length" @click="undo" title="撤销" aria-label="撤销"><Icon name="undo" />撤销</button>
        <button :disabled="!redoStack.length" @click="redo" title="重做" aria-label="重做"><Icon name="redo" />重做</button>
      </div>
    </div>
  </header>

  <main class="shell workspace">
    <div v-if="view === 'list'" class="welcome">
      <h1>{{ greeting }}，今天想完成什么？</h1>
      <div><Icon name="calendar" />{{ today.monthDay }} <span>{{ today.weekday }}</span></div>
    </div>
    <div v-else class="view-heading">
      <h1>{{ view === 'calendar' ? '任务日历' : '计划报告' }}</h1>
      <span v-if="view === 'calendar'">待办按截止日，已完成按完成日</span>
    </div>

    <CalendarView
      v-if="view === 'calendar'"
      :tasks="tasks"
      @show-task="showTaskFromCalendar"
    />

    <!-- 报告视图 -->
    <div v-else-if="view === 'report'" class="report-view">
      <div class="report-nav">
        <div class="mode-switch">
          <button :class="{ on: reportType === 'day' }" @click="switchReportType('day')">日</button>
          <button :class="{ on: reportType === 'week' }" @click="switchReportType('week')">周</button>
          <button :class="{ on: reportType === 'month' }" @click="switchReportType('month')">月</button>
        </div>
        <div class="report-nav-right">
          <button type="button" aria-label="上一个" @click="moveReport(-1)">‹</button>
          <span class="report-title" aria-live="polite">{{ reportRange().label }}</span>
          <button type="button" aria-label="下一个" @click="moveReport(1)">›</button>
          <button type="button" class="report-today" @click="goReportToday">今天</button>
          <DatePicker
            :model-value="reportCursor"
            :enable-time-picker="false"
            :clearable="false"
            :teleport="true"
            auto-apply
            @update:model-value="onReportDateChange"
          >
            <template #trigger>
              <button type="button" class="report-jump" title="跳转到某一天"><Icon name="calendar" /></button>
            </template>
          </DatePicker>
        </div>
      </div>

      <div class="report-summary">
        <div class="sum-cards">
          <div class="sum-card">
            <div class="sum-num">{{ reportSummary.total }}</div>
            <div class="sum-label">任务总数</div>
          </div>
          <div class="sum-card">
            <div class="sum-num">{{ reportSummary.completed }}</div>
            <div class="sum-label">已完成</div>
          </div>
          <div class="sum-card">
            <div class="sum-num">{{ reportSummary.pct }}%</div>
            <div class="sum-label">完成率</div>
          </div>
        </div>

        <div class="pie-row">
          <div class="pie-card">
            <div class="pie-title">优先级分布</div>
            <div class="pie" :style="priorityPie"></div>
            <div class="pie-legend">
              <div class="legend-item" v-for="(v, k) in reportSummary.pri" :key="k">
                <span class="legend-dot" :style="{ background: PRI_COLORS[k] }"></span>
                <span class="legend-label">{{ k }}</span>
                <span class="legend-val">{{ v }}</span>
              </div>
            </div>
          </div>
          <div class="pie-card">
            <div class="pie-title">状态分布</div>
            <div class="pie" :style="statusPie"></div>
            <div class="pie-legend">
              <div class="legend-item" v-for="(v, k) in reportSummary.status" :key="k">
                <span class="legend-dot" :style="{ background: STATUS_COLORS[k] }"></span>
                <span class="legend-label">{{ statusLabel(k) }}</span>
                <span class="legend-val">{{ v }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="report-tasks">
        <button type="button" class="report-tasks-toggle" :aria-expanded="showReportTasks" @click="showReportTasks = !showReportTasks">
          <span class="rt-arrow" :class="{ open: showReportTasks }">›</span>
          详细任务（{{ allReportTasks.length }}）
        </button>
        <div v-if="showReportTasks" class="report-tasks-list">
          <div v-if="reportType === 'month'" class="rt-week-nav">
            <button type="button" @click="moveMonthWeek(-1)">‹</button>
            <span class="rt-week-title">{{ monthWeeks[monthWeekIndex]?.start.getMonth() + 1 }}月{{ monthWeeks[monthWeekIndex]?.start.getDate() }}日 – {{ monthWeeks[monthWeekIndex]?.end.getMonth() + 1 }}月{{ monthWeeks[monthWeekIndex]?.end.getDate() }}日</span>
            <button type="button" @click="moveMonthWeek(1)">›</button>
          </div>
          <div v-if="allReportTasks.length === 0" class="report-tasks-empty">本区间无任务</div>
          <template v-for="g in reportGroupedTasks" :key="g.key">
            <div v-if="g.label" class="rt-day-label">{{ g.label }}</div>
            <div v-if="g.tasks.length === 0" class="rt-day-empty">无任务</div>
            <div v-for="t in g.tasks" :key="t.id" class="report-task-item" tabindex="0" role="button"
              :aria-expanded="expandedReportTaskIds.has(t.id)" @keydown.enter="toggleReportTask(t.id)"
              @keydown.space.prevent="toggleReportTask(t.id)" :class="{ done: t.status === 'done' }" @click="toggleReportTask(t.id)">
              <div class="rt-row">
                <span class="rt-expand" :class="{ open: expandedReportTaskIds.has(t.id) }">›</span>
                <span class="rt-pri" :class="t.priority">{{ t.priority }}</span>
                <span class="rt-title">{{ t.title }}</span>
                <span class="rt-status" :class="t.status">{{ statusLabel(t.status) }}</span>
              </div>
              <div v-if="t.ddl || t.completedAt" class="rt-meta">
                <span v-if="t.ddl">截止 {{ fmtDdl(t.ddl) }}</span>
                <span v-if="t.completedAt">· 完成 {{ fmtCompletedAt(t.completedAt) }}</span>
                <span v-if="isOverdueDone(t)" class="rt-overdue">逾期完成</span>
              </div>
              <template v-if="expandedReportTaskIds.has(t.id)">
                <div v-if="t.subtasks && t.subtasks.length" class="rt-subtasks">
                  <div v-for="s in t.subtasks" :key="s.id" class="rt-subtask" :class="{ done: s.done }">
                    <span class="rt-subtask-check">{{ s.done ? '✓' : '○' }}</span>
                    <span>{{ s.title }}</span>
                  </div>
                </div>
                <div v-if="t.note" class="rt-note-full" v-html="renderMd(t.note)"></div>
              </template>
            </div>
          </template>
        </div>
      </div>

      <div class="report-body">
        <div v-if="reportEditing" class="report-edit">
          <div class="report-edit-head">
            <span class="report-edit-label">编辑报告</span>
            <button type="button" class="report-copy" @mousedown.prevent @click="copyReport">{{ reportCopied ? '✓ 已复制' : '复制' }}</button>
          </div>
          <textarea
            ref="reportTextarea"
            v-model="reportDraft"
            rows="16"
            placeholder="Markdown 报告…"
          ></textarea>
          <div v-if="reportError" role="alert">{{ reportError }}</div>
          <div class="report-edit-actions">
            <button type="button" class="mini" @click="cancelReport">取消</button>
            <button type="button" class="mini primary" @click="saveReport">保存</button>
          </div>
        </div>
        <div v-else class="report-content" @click="!reportLoading && !reportError && !$event.target.closest('a') && startEditReport()">
          <button v-if="!reportLoading && !reportError" type="button" class="report-edit-link" @click.stop="startEditReport">
            <Icon name="edit" :size="16" />{{ reportContent ? '编辑报告' : '写报告' }}
          </button>
          <div v-if="reportLoading" class="report-hint">正在加载…</div>
          <div v-else-if="reportError" class="report-error">{{ reportError }} <button @click.stop="loadReport">重试</button></div>
          <div v-else-if="reportContent" class="report-preview" v-html="renderMd(reportContent)"></div>
          <div v-else class="report-hint">这段时间还没有报告，点击这里开始写。</div>
        </div>
      </div>
    </div>

    <!-- 未完成任务按创建日期分周，已完成任务按完成日期分周。 -->
    <div v-else class="planner">
      <section class="board panel" aria-label="任务清单">
        <div class="board-head">
          <h2>任务清单 <span v-if="!error && !loading" class="count">{{ taskCount }}</span></h2>
          <div class="week-nav">
            <button class="icon-btn" aria-label="上一周" @click="moveWeek(-1)"><Icon name="left" /></button>
            <span aria-live="polite">{{ weekTitle }}</span>
            <button class="icon-btn" aria-label="下一周" @click="moveWeek(1)"><Icon name="right" /></button>
            <button class="week-today" @click="goThisWeek">本周</button>
          </div>
        </div>
        <form class="new-task" @submit.prevent="addTask">
          <input ref="newTaskInput" v-model="newTitle" :readonly="adding" aria-label="任务名称"
            placeholder="输入新任务，按 Enter 添加" />
          <Dropdown v-model="newPriority" :options="PRIORITY_OPTIONS">
            <template #trigger>
              <span class="pri" :class="newPriority" title="新任务优先级">
                <Icon name="flag" :size="16" />{{ newPriority }}<Icon name="down" :size="13" />
              </span>
            </template>
          </Dropdown>
          <button type="submit" class="add-btn" aria-label="添加任务" :disabled="adding || loading || !!error"
            @click="!newTitle.trim() && focusNewTask()"><Icon name="plus" />{{ adding ? '添加中' : '添加任务' }}</button>
        </form>
        <p v-if="addError" role="alert">{{ addError }}</p>
        <FilterBar
          :current-week="isCurrentWeek"
          v-model:keyword="filterKeyword"
          v-model:priorities="filterPriorities"
          v-model:statuses="filterStatuses"
          v-model:ddl="filterDdl"
          @clear="clearFilters"
        />

        <EmptyState
          v-if="error"
          icon="error"
          title="无法加载任务"
          action-text="重新加载"
          @action="loadTasks()"
          :description="error"
        />

        <EmptyState
          v-else-if="loading"
          loading
          title="正在加载任务…"
        />

        <EmptyState
          v-else-if="!taskCount && hasActiveFilters"
          icon="search"
          title="这一周没有匹配的任务"
          description="试试其他关键词，或切换到其他周。"
          action-text="清除筛选"
          @action="clearFilters"
        />
        <EmptyState
          v-else-if="!taskCount"
          icon="clipboard"
          :title="isCurrentWeek ? '本周还没有任务' : '这一周没有任务'"
          :description="isCurrentWeek ? '在上方写下第一件想做的事吧。' : '已完成任务按完成日期显示，其他任务按创建日期显示。'"
          :action-text="latestTaskDate ? '查看最近有任务的一周' : '添加任务'"
          @action="latestTaskDate ? weekCursor = new Date(latestTaskDate) : focusNewTask()"
        />

        <div v-else class="week-list">
          <div
            v-for="day in groupedByDay"
            :key="day.key"
            class="day-group"
            :class="{ today: isToday(day.date) }"
          >
            <div class="day-head">
              <span class="day-weekday">{{ isToday(day.date) ? '今天' : weekdayName(day.date) }}</span>
              <span class="day-date">{{ day.date.getMonth() + 1 }}月{{ day.date.getDate() }}日</span>
              <span class="day-count">{{ day.tasks.length }} 个任务</span>
            </div>
            <div
              v-for="t in day.tasks"
              :key="t.id"
              class="task"
              :class="{ done: t.status === 'done' }"
            >
              <div class="task-row">
                <button
                  type="button"
                  class="task-check"
                  :aria-label="t.status === 'done' ? '标记为未完成' : '标记为已完成'"
                  @click="toggleTaskDone(t)"
                >
                  <svg viewBox="0 0 12 12" fill="none" aria-hidden="true">
                    <path
                      d="M2.5 6.5 L5 9 L9.5 3.5"
                      stroke="currentColor"
                      stroke-width="2"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                  </svg>
                </button>

                <div class="task-main">
                  <input
                    v-if="editingTitleId === t.id"
                    v-focus
                    v-model="titleDraft"
                    class="title-input"
                    type="text"
                    @keyup.enter="saveTitle(t)"
                    @keyup.esc="editingTitleId = null"
                    @blur="saveTitle(t)"
                  />
                  <span v-else class="task-title" role="button" tabindex="0" :aria-expanded="expanded.has(t.id)"
                    @keydown.enter="toggleExpand(t.id)" @keydown.space.prevent="toggleExpand(t.id)"
                    @click="toggleExpand(t.id)" @dblclick="startEditTitle(t)">{{ t.title }}</span>

                  <div class="task-meta">
                    <DatePicker
                      :model-value="t.ddl ? new Date(t.ddl) : null"
                      :enable-time-picker="true"
                      :clearable="true"
                      :teleport="true"
                      auto-apply
                      :time-config="{ timePickerInline: true }"
                      :config="{ closeOnAutoApply: false }"
                      @update:model-value="onDdlChange(t, $event)"
                    >
                      <template #trigger>
                        <button
                          type="button"
                          class="task-ddl"
                          :class="[t.ddl ? ddlClass(t.ddl, t.status) : 'empty']"
                        >
                          <Icon name="clock" :size="14" /><span v-if="t.ddl">{{ ddlText(t.ddl, t.status) }}</span>
                          <span v-else>设置截止时间</span>
                        </button>
                      </template>
                    </DatePicker>
                    <span v-if="t.subtasks?.length" title="子任务进度"><Icon name="list" :size="15" />{{ progress(t).done }}/{{ progress(t).total }}</span>
                    <Icon v-if="t.note" name="note" :size="14" />
                    <span v-if="t.status === 'done' && t.completedAt" class="task-completed">
                      ✓ {{ fmtCompletedAt(t.completedAt) }}
                    </span>
                  </div>
                </div>

                <div class="task-actions">
                  <Dropdown
                    :model-value="t.priority"
                    :options="PRIORITY_OPTIONS"
                    @update:model-value="patchTask(t, { priority: $event })"
                  >
                    <template #trigger>
                      <span class="pri" :class="t.priority"><Icon name="flag" :size="15" />{{ t.priority }}</span>
                    </template>
                  </Dropdown>
                  <Dropdown
                    :model-value="t.status"
                    :options="STATUSES"
                    @update:model-value="changeStatus(t, $event)"
                  >
                    <template #trigger>
                      <span class="st" :class="t.status">{{ statusLabel(t.status) }}<Icon name="down" :size="13" /></span>
                    </template>
                  </Dropdown>
                  <button
                    type="button"
                    class="task-expand"
                    :aria-expanded="expanded.has(t.id)"
                    :aria-label="expanded.has(t.id) ? '收起详情' : '展开详情'"
                    @click="toggleExpand(t.id)"
                  >
                    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
                      <path
                        d="M3.5 5.5 L7 9 L10.5 5.5"
                        stroke="currentColor"
                        stroke-width="1.5"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                      />
                    </svg>
                  </button>
                </div>
              </div>

              <!-- 展开区：子任务 + 备注 + 删除 -->
              <div v-if="expanded.has(t.id)" class="detail">
                <!-- 进度条 -->
                <div v-if="progress(t).total > 0" class="progress-row">
                  <div class="bar"><div class="fill" :style="{ width: progress(t).pct + '%' }"></div></div>
                  <span class="progress-text">{{ progress(t).done }}/{{ progress(t).total }}</span>
                </div>

                <!-- 子任务 -->
                <div class="subtasks">
                  <div v-for="s in t.subtasks || []" :key="s.id" class="subtask">
                    <label class="circle-check">
                      <input
                        type="checkbox"
                        :checked="s.done"
                        @change="toggleSubtask(t, s)"
                      />
                      <span class="circle"></span>
                    </label>
                    <span :class="{ done: s.done }">{{ s.title }}</span>
                    <button class="mini danger" @click="removeSubtask(t, s)">删</button>
                  </div>
                  <div class="subtask-add">
                    <input
                      v-model="t._newSub"
                      type="text"
                      placeholder="加个子任务…"
                      @keyup.enter="addSubtask(t)"
                    />
                    <button class="mini" @click="addSubtask(t)">加</button>
                  </div>
                </div>

                <!-- 备注 -->
                <div class="note">
                  <div v-if="editingNoteId === t.id" class="note-edit">
                    <textarea v-focus v-model="noteDraft" rows="5" placeholder="Markdown 备注…"></textarea>
                    <div class="note-actions">
                      <button class="mini" @click="saveNote(t)">保存</button>
                      <button class="mini" @click="cancelNote">取消</button>
                    </div>
                  </div>
                  <div v-else class="note-view" tabindex="0" role="button" @keydown.enter.self="startEditNote(t)"
                    @click="!$event.target.closest('a') && startEditNote(t)">
                    <div v-if="t.note" v-html="renderMd(t.note)"></div>
                    <span v-else class="note-hint">＋ 添加备注</span>
                  </div>
                </div>

                <div class="actions">
                  <button @click="startEditTitle(t)">编辑标题</button>
                  <button class="danger" @click="removeTask(t)">删除任务</button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <aside class="sidebar">
        <section class="weekly-goal panel">
          <div class="side-head">
            <h2><Icon name="goal" :size="21" />本周目标</h2>
            <button v-if="!editingGoal && !goalError" class="icon-btn" aria-label="编辑本周目标" @click="startEditGoal"><Icon name="edit" :size="17" /></button>
          </div>
          <div v-if="goalError" role="alert">{{ goalError }} <button v-if="!editingGoal" @click="loadWeeklyGoal">重试</button></div>
          <textarea v-if="editingGoal" ref="goalInput" v-model="goalDraft" rows="4" aria-label="本周目标"
            placeholder="写下本周目标，支持 Markdown" @blur="saveGoal" @keydown.esc="editingGoal = false"
            @keydown.ctrl.enter.exact="saveGoal" @keydown.meta.enter.exact="saveGoal"></textarea>
          <div v-else-if="weeklyGoal?.text" class="weekly-goal-md" @click="onGoalViewClick" v-html="renderMd(weeklyGoal.text)"></div>
          <button v-else-if="!goalError" class="set-goal" @click="startEditGoal"><Icon name="plus" :size="16" />设置本周目标</button>
        </section>
        <WeekCalendar :cursor="weekCursor" :tasks="tasks" @select="weekCursor = $event" />
      </aside>
    </div>
  </main>

  <!-- 日历任务详情弹窗 -->
  <TaskPopup
    v-if="calendarPopupTask"
    :task="calendarPopupTask"
    @close="calendarPopupTask = null"
    @save="savePopupTask"
    @save-status="savePopupStatus"
    @remove="removePopupTask"
  />
</template>
