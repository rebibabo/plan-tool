<script setup>
import Icon from './Icon.vue'
import { reactive, onMounted, onBeforeUnmount, ref, nextTick } from 'vue'
import MarkdownIt from 'markdown-it'
import Dropdown from './Dropdown.vue'
import { VueDatePicker as DatePicker } from '@vuepic/vue-datepicker'
import '@vuepic/vue-datepicker/dist/main.css'

const props = defineProps({
  task: { type: Object, required: true },
})
const emit = defineEmits(['close', 'save', 'remove', 'save-status'])

const md = new MarkdownIt({ breaks: true, linkify: true })
const closeBtn = ref(null)

const PRIORITY_OPTIONS = [
  { value: 'P0', label: 'P0' },
  { value: 'P1', label: 'P1' },
  { value: 'P2', label: 'P2' },
]
const STATUS_OPTIONS = [
  { value: 'todo', label: '未开始' },
  { value: 'doing', label: '进行中' },
  { value: 'done', label: '已完成' },
  { value: 'blocked', label: '受阻' },
]

// 本地草稿，避免编辑时直接改动父级任务导致重绘。
const draft = reactive(JSON.parse(JSON.stringify(props.task)))

draft._newSub = ''

// 备注编辑态：默认渲染 Markdown，点击进入编辑，失焦切回渲染。
const editingNote = ref(false)
const noteTextarea = ref(null)

async function startEditNote() {
  editingNote.value = true
  await nextTick()
  noteTextarea.value?.focus()
}

function toISO(d) {
  if (!d) return null
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:00`
}

function fmtDdl(ddl) {
  if (!ddl) return ''
  const d = new Date(ddl)
  const base = `${d.getMonth() + 1}月${d.getDate()}日`
  const hasTime = d.getHours() !== 0 || d.getMinutes() !== 0
  return hasTime
    ? `${base} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
    : base
}

function onDdlChange(val) {
  const d = Array.isArray(val) ? val[0] : val
  draft.ddl = toISO(d)
}

function progress() {
  const subs = draft.subtasks || []
  const done = subs.filter((s) => s.done).length
  return { done, total: subs.length, pct: subs.length ? Math.round((done / subs.length) * 100) : 0 }
}

function addSubtask() {
  const title = (draft._newSub || '').trim()
  if (!title) return
  draft.subtasks = [...(draft.subtasks || []), { id: `s-${Date.now()}`, title, done: false }]
  draft._newSub = ''
}

function toggleSubtask(sub) {
  draft.subtasks = draft.subtasks.map((s) => (s.id === sub.id ? { ...s, done: !s.done } : s))
}

function removeSubtask(sub) {
  draft.subtasks = draft.subtasks.filter((s) => s.id !== sub.id)
}

function save() {
  const fields = {
    title: draft.title,
    priority: draft.priority,
    status: draft.status,
    ddl: draft.ddl,
    note: draft.note,
    subtasks: draft.subtasks,
  }
  // 弹窗打开期间，Hook 可能已更新备注或完成状态。仅提交用户修改过的字段。
  for (const key of Object.keys(fields)) {
    if (JSON.stringify(fields[key]) === JSON.stringify(props.task[key])) delete fields[key]
  }
  emit('save', fields)
}

// 快捷完成：切换 done/todo，记录完成时间，保存但不关闭弹窗。
function toggleDone() {
  if (draft.status === 'done') {
    if (!confirm('确定把该任务改回「未完成」吗？完成时间将被清除。')) return
    draft.status = 'todo'
    draft.completedAt = null
  } else {
    draft.status = 'done'
    draft.completedAt = new Date().toISOString()
  }
  emit('save-status', { status: draft.status, completedAt: draft.completedAt })
}

function fmtCompletedAt(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getMonth() + 1}月${d.getDate()}日 ${p(d.getHours())}:${p(d.getMinutes())}`
}

// 状态下拉切换时同步维护 completedAt（与「标记完成」按钮一致）。
function onStatusChange(status) {
  draft.status = status
  if (status === 'done' && !draft.completedAt) {
    draft.completedAt = new Date().toISOString()
  } else if (status !== 'done') {
    draft.completedAt = null
  }
}

function onKeydown(e) {
  if (e.key === 'Escape') {
    e.preventDefault()
    emit('close')
  }
}

onMounted(() => {
  closeBtn.value?.focus()
  document.addEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <div class="popup-backdrop" @click.self="emit('close')">
    <div class="popup-card" role="dialog" aria-modal="true" aria-labelledby="popup-title">
      <button ref="closeBtn" type="button" class="popup-close" aria-label="关闭" @click="emit('close')">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
          <path d="M3 3 L11 11 M11 3 L3 11" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
      </button>

      <div class="popup-field">
        <label for="popup-title">标题</label>
        <input id="popup-title" v-model="draft.title" type="text" @keyup.enter="save" />
      </div>

      <div v-if="draft.status === 'done' && draft.completedAt" class="popup-completed">
        ✓ 完成于 {{ fmtCompletedAt(draft.completedAt) }}
      </div>

      <div class="popup-row">
        <div class="popup-field">
          <label>优先级</label>
          <Dropdown :model-value="draft.priority" :options="PRIORITY_OPTIONS" @update:model-value="draft.priority = $event" />
        </div>
        <div class="popup-field">
          <label>状态</label>
          <Dropdown :model-value="draft.status" :options="STATUS_OPTIONS" @update:model-value="onStatusChange" />
        </div>
      </div>

      <div class="popup-field">
        <label>截止时间</label>
        <DatePicker
          :model-value="draft.ddl ? new Date(draft.ddl) : null"
          :enable-time-picker="true"
          :clearable="true"
          :teleport="true"
          auto-apply
          :time-config="{ timePickerInline: true }"
          :config="{ closeOnAutoApply: false }"
          @update:model-value="onDdlChange"
        >
          <template #trigger>
            <button type="button" class="popup-ddl-btn" :class="{ empty: !draft.ddl }">
              <span v-if="draft.ddl"><Icon name="clock" :size="15" /> {{ fmtDdl(draft.ddl) }}</span>
              <span v-else>+ 设置截止时间</span>
            </button>
          </template>
        </DatePicker>
      </div>

      <div class="popup-section">
        <div class="popup-section-title">子任务</div>
        <ul v-if="draft.subtasks?.length" class="popup-subtasks">
          <li v-for="s in draft.subtasks" :key="s.id" :class="{ done: s.done }">
            <label class="sub-check">
              <input type="checkbox" :checked="s.done" @change="toggleSubtask(s)" />
              <span class="circle">{{ s.done ? '✓' : '' }}</span>
            </label>
            <span>{{ s.title }}</span>
            <button type="button" class="mini danger" @click="removeSubtask(s)">删</button>
          </li>
        </ul>
        <div class="popup-subtask-add">
          <input v-model="draft._newSub" type="text" placeholder="添加子任务…" @keyup.enter="addSubtask" />
          <button type="button" class="mini" @click="addSubtask">加</button>
        </div>
      </div>

      <div class="popup-section">
        <div class="popup-section-title">备注</div>
        <div v-if="editingNote" class="note-edit">
          <textarea
            ref="noteTextarea"
            v-model="draft.note"
            rows="5"
            placeholder="Markdown 备注…"
            @blur="editingNote = false"
          ></textarea>
        </div>
        <div v-else class="note-view" @click="startEditNote">
          <div v-if="draft.note" v-html="md.render(draft.note)"></div>
          <span v-else class="note-hint">＋ 添加备注</span>
        </div>
      </div>

      <div class="popup-actions">
        <div class="popup-actions-left">
          <button
            type="button"
            class="done-toggle"
            :class="{ on: draft.status === 'done' }"
            @click="toggleDone"
          >
            {{ draft.status === 'done' ? '✓ 已完成' : '○ 标记完成' }}
          </button>
          <button type="button" class="danger" @click="emit('remove')">删除</button>
        </div>
        <div class="popup-actions-right">
          <button type="button" @click="emit('close')">取消</button>
          <button type="button" class="primary" @click="save">保存</button>
        </div>
      </div>
    </div>
  </div>
</template>
