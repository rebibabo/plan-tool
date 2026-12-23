<script setup>
import { ref, computed } from 'vue'
import { addDays, calendarDate, dayKey as fmtDay, weekStart } from '../dates'
import EmptyState from './EmptyState.vue'

const props = defineProps({ tasks: { type: Array, default: () => [] } })
const emit = defineEmits(['show-task'])

const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日']
const viewMode = ref('month') // month | week | day
const cursor = ref(new Date()) // 当前浏览的日期

// 每个任务只显示一次，所有日历视图共用同一份分组。
const byDate = computed(() => {
  const map = {}
  for (const t of props.tasks) {
    const date = calendarDate(t)
    if (!date) continue
    const key = fmtDay(new Date(date))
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
  const start = weekStart(first)
  const cells = []
  for (let i = 0; i < 42; i++) cells.push(addDays(start, i))
  return cells
})

// 周视图：本周周一开始 7 天。
const weekCells = computed(() => {
  const start = weekStart(cursor.value)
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
  selectedDay.value = null
  const d = new Date(cursor.value)
  if (viewMode.value === 'month') d.setMonth(d.getMonth() + dir, 1)
  else if (viewMode.value === 'week') d.setDate(d.getDate() + dir * 7)
  else d.setDate(d.getDate() + dir)
  cursor.value = d
}
function goToday() {
  selectedDay.value = null
  cursor.value = new Date()
}

// 切换视图时回到今天，避免沿用之前浏览的日期。
function switchMode(mode) {
  selectedDay.value = null
  viewMode.value = mode
  cursor.value = new Date()
}

const todayKey = fmtDay(new Date())
const selectedDay = ref(null)
const agendaDay = computed(() => selectedDay.value || cursor.value)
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
          <button class="month-pick" :aria-pressed="fmtDay(cell) === fmtDay(agendaDay)"
            :aria-label="fmtDay(cell) + '，' + tasksOn(cell).length + ' 个任务'" @click="selectedDay = cell">
            {{ cell.getDate() }}
            <span v-if="tasksOn(cell).length" class="due-dots">
              <i v-for="t in tasksOn(cell).slice(0, 3)" :key="t.id" :class="[t.priority, { done: t.status === 'done' }]"></i>
            </span>
          </button>
          <span class="cell-day">{{ cell.getDate() }}</span>
          <div class="cell-tasks">
            <button
              v-for="t in tasksOn(cell)"
              :key="t.id"
              type="button"
              class="cell-task pri-chip" :title="t.title"
              :class="[t.priority, { done: t.status === 'done' }]"
              @click="emit('show-task', t)"
            >
              {{ t.title }}
            </button>
          </div>
        </div>
      </div>
      <div class="month-agenda" aria-live="polite">
        <h2>{{ agendaDay.getMonth() + 1 }}月{{ agendaDay.getDate() }}日</h2>
        <div v-if="!tasksOn(agendaDay).length">这天没有任务</div>
        <button v-for="t in tasksOn(agendaDay)" :key="t.id" class="cell-task pri-chip" :title="t.title"
          :class="[t.priority, { done: t.status === 'done' }]" @click="emit('show-task', t)">
          {{ t.title }}
        </button>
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
            class="cell-task pri-chip" :title="t.title"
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
        title="这天没有任务"
        description="未设置截止时间的待办可以在任务列表中查看。"
      />
      <div v-else class="day-tasks">
        <button
          v-for="t in tasksOn(cursor)"
          :key="t.id"
          type="button"
          class="cell-task pri-chip" :title="t.title"
          :class="[t.priority, { done: t.status === 'done' }]"
          @click="emit('show-task', t)"
        >
          {{ t.title }}
        </button>
      </div>
    </div>
  </div>
</template>
