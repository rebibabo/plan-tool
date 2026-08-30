<script setup>
import { ref, computed } from 'vue'
import EmptyState from './EmptyState.vue'

const props = defineProps({ tasks: { type: Array, default: () => [] } })
const emit = defineEmits(['show-task'])

const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日']
const viewMode = ref('month') // month | week | day
const cursor = ref(new Date()) // 当前浏览的日期

// ---- 日期工具 ----
function startOfDay(d) {
  const x = new Date(d)
  x.setHours(0, 0, 0, 0)
  return x
}
function addDays(d, n) {
  const x = new Date(d)
  x.setDate(x.getDate() + n)
  return x
}
function fmtDay(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
function isSameDay(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

// 有 ddl 的任务 → 按日期归集。无 ddl 的不进日历。
const byDate = computed(() => {
  const map = {}
  for (const t of props.tasks) {
    if (!t.ddl) continue
    const key = fmtDay(new Date(t.ddl))
    ;(map[key] ||= []).push(t)
  }
  return map
})

function tasksOn(d) {
  return byDate.value[fmtDay(d)] || []
}

// 月视图：当月 42 格，从周一开始。
const monthCells = computed(() => {
  const first = new Date(cursor.value.getFullYear(), cursor.value.getMonth(), 1)
  const offset = (first.getDay() + 6) % 7 // 周一=0
  const start = addDays(first, -offset)
  const cells = []
  for (let i = 0; i < 42; i++) cells.push(addDays(start, i))
  return cells
})

// 周视图：本周周一开始 7 天。
const weekCells = computed(() => {
  const d = new Date(cursor.value)
  const offset = (d.getDay() + 6) % 7
  const start = addDays(d, -offset)
  return Array.from({ length: 7 }, (_, i) => addDays(start, i))
})

const dayTitle = computed(() => {
  const d = cursor.value
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`
})
const monthTitle = computed(() => {
  const d = cursor.value
  return `${d.getFullYear()}年${d.getMonth() + 1}月`
})
const weekTitle = computed(() => {
  const cells = weekCells.value
  const a = cells[0]
  const b = cells[6]
  return `${a.getMonth() + 1}月${a.getDate()}日 – ${b.getMonth() + 1}月${b.getDate()}日`
})

function move(dir) {
  const d = new Date(cursor.value)
  if (viewMode.value === 'month') d.setMonth(d.getMonth() + dir)
  else if (viewMode.value === 'week') d.setDate(d.getDate() + dir * 7)
  else d.setDate(d.getDate() + dir)
  cursor.value = d
}
function goToday() {
  cursor.value = new Date()
}

// 切换视图时回到今天，避免沿用之前浏览的日期。
function switchMode(mode) {
  viewMode.value = mode
  cursor.value = new Date()
}

const todayKey = fmtDay(new Date())
</script>

<template>
  <div class="calendar">
    <div class="cal-toolbar">
      <div class="mode-switch">
        <button :class="{ on: viewMode === 'month' }" @click="switchMode('month')">月</button>
        <button :class="{ on: viewMode === 'week' }" @click="switchMode('week')">周</button>
        <button :class="{ on: viewMode === 'day' }" @click="switchMode('day')">日</button>
      </div>
      <div class="cal-nav">
        <button aria-label="上一个" @click="move(-1)">‹</button>
        <span class="cal-title" aria-live="polite">
          {{ viewMode === 'month' ? monthTitle : viewMode === 'week' ? weekTitle : dayTitle }}
        </span>
        <button aria-label="下一个" @click="move(1)">›</button>
        <button class="today-btn" aria-label="今天" @click="goToday">今天</button>
      </div>
    </div>

    <!-- 月视图 -->
    <div v-if="viewMode === 'month'" class="calendar-scroll">
      <div class="month-grid">
        <div v-for="w in WEEKDAYS" :key="w" class="weekday">{{ w }}</div>
        <div
          v-for="cell in monthCells"
          :key="fmtDay(cell)"
          class="cell"
          :class="{ dim: cell.getMonth() !== cursor.getMonth(), today: fmtDay(cell) === todayKey }"
        >
          <span class="cell-day">{{ cell.getDate() }}</span>
          <div class="cell-tasks">
            <button
              v-for="t in tasksOn(cell)"
              :key="t.id"
              type="button"
              class="cell-task pri-chip"
              :class="[t.priority, { done: t.status === 'done' }]"
              @click="emit('show-task', t)"
            >
              {{ t.title }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 周视图 -->
    <div v-else-if="viewMode === 'week'" class="week-grid">
      <div
        v-for="cell in weekCells"
        :key="fmtDay(cell)"
        class="week-col"
        :class="{ today: fmtDay(cell) === todayKey }"
      >
        <div class="week-head">
          <span class="wday">周{{ WEEKDAYS[(cell.getDay() + 6) % 7] }}</span>
          <span class="wdate">{{ cell.getMonth() + 1 }}/{{ cell.getDate() }}</span>
        </div>
        <div class="week-tasks">
          <button
            v-for="t in tasksOn(cell)"
            :key="t.id"
            type="button"
            class="cell-task pri-chip"
            :class="[t.priority, { done: t.status === 'done' }]"
            @click="emit('show-task', t)"
          >
            {{ t.title }}
          </button>
        </div>
      </div>
    </div>

    <!-- 日视图 -->
    <div v-else class="day-view">
      <EmptyState
        v-if="tasksOn(cursor).length === 0"
        icon="calendar"
        title="这天没有到期任务"
        description="休息一下吧，或者去列表页添加新任务。"
      />
      <div v-else class="day-tasks">
        <button
          v-for="t in tasksOn(cursor)"
          :key="t.id"
          type="button"
          class="cell-task pri-chip"
          :class="[t.priority, { done: t.status === 'done' }]"
          @click="emit('show-task', t)"
        >
          {{ t.title }}
        </button>
      </div>
    </div>
  </div>
</template>
