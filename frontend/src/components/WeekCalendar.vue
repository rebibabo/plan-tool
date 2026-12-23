<script setup>
import { computed, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { addDays, dayKey, weekStart, listDate } from '../dates'

const props = defineProps({
  cursor: { type: Date, required: true },
  tasks: { type: Array, required: true },
})
defineEmits(['select'])

const month = ref(props.cursor)
watch(() => props.cursor, date => { month.value = date })
const monthTitle = computed(() => `${month.value.getFullYear()}年${month.value.getMonth() + 1}月`)
const counts = computed(() => {
  const map = new Map()
  for (const t of props.tasks) {
    if (!listDate(t)) continue
    const key = dayKey(new Date(listDate(t)))
    map.set(key, (map.get(key) || 0) + 1)
  }
  return map
})
const cells = computed(() => {
  const y = month.value.getFullYear()
  const m = month.value.getMonth()
  const start = weekStart(new Date(y, m, 1))
  const days = []
  const active = weekStart(props.cursor)
  const today = dayKey(new Date())
  for (let i = 0; i < 42; i++) {
    const date = addDays(start, i)
    if (i >= 28 && i % 7 === 0 && date.getMonth() !== m) break
    const key = dayKey(date)
    days.push({
      date, key, count: counts.value.get(key) || 0,
      selected: date >= active && date < addDays(active, 7),
      today: key === today, outside: date.getMonth() !== m,
    })
  }
  return days
})
function move(dir) {
  month.value = new Date(month.value.getFullYear(), month.value.getMonth() + dir, 1)
}
</script>

<template>
  <section class="week-calendar panel" aria-label="按任务日期选周">
    <div class="side-head">
      <h2 aria-live="polite">{{ monthTitle }}</h2>
      <button class="icon-btn" aria-label="上个月" @click="move(-1)"><Icon name="left" /></button>
      <button class="icon-btn" aria-label="下个月" @click="move(1)"><Icon name="right" /></button>
    </div>
    <div class="mini-grid">
      <span v-for="w in '一二三四五六日'" :key="w">{{ w }}</span>
      <button v-for="d in cells" :key="d.key" :class="{ selected: d.selected, outside: d.outside }"
        :aria-pressed="d.selected" :aria-current="d.today ? 'date' : undefined"
        :title="`${d.key} 有 ${d.count} 个任务，查看所在周`" @click="$emit('select', d.date)">
        <span :class="{ marked: d.count, current: d.today }">{{ d.date.getDate() }}</span>
      </button>
    </div>
    <div class="calendar-key">有任务的日期</div>
  </section>
</template>
