<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  keyword: { type: String, default: '' },
  priorities: { type: Array, default: () => [] },
  statuses: { type: Array, default: () => [] },
  ddl: { type: String, default: 'all' },
})

const emit = defineEmits([
  'update:keyword',
  'update:priorities',
  'update:statuses',
  'update:ddl',
  'clear',
])

const expanded = ref(false)

const PRIORITIES = ['P0', 'P1', 'P2']
const STATUSES = [
  { value: 'todo', label: '未开始' },
  { value: 'doing', label: '进行中' },
  { value: 'done', label: '已完成' },
  { value: 'blocked', label: '受阻' },
]
const DDL_FILTERS = [
  { value: 'all', label: '全部' },
  { value: 'has', label: '有截止' },
  { value: 'none', label: '无截止' },
  { value: 'today', label: '今天' },
  { value: 'overdue', label: '已过期' },
]

const hasFilters = computed(() => {
  return (
    props.keyword ||
    props.priorities.length > 0 ||
    props.statuses.length > 0 ||
    props.ddl !== 'all'
  )
})

function togglePriority(p) {
  const next = [...props.priorities]
  const i = next.indexOf(p)
  if (i >= 0) next.splice(i, 1)
  else next.push(p)
  emit('update:priorities', next)
}

function toggleStatus(s) {
  const next = [...props.statuses]
  const i = next.indexOf(s)
  if (i >= 0) next.splice(i, 1)
  else next.push(s)
  emit('update:statuses', next)
}

function setDdl(value) {
  emit('update:ddl', value)
}

function clear() {
  emit('update:keyword', '')
  emit('update:priorities', [])
  emit('update:statuses', [])
  emit('update:ddl', 'all')
  emit('clear')
}
</script>

<template>
  <div class="filter-chips">
    <button
      v-for="p in PRIORITIES"
      :key="p"
      type="button"
      class="filter-chip"
      :class="{ on: priorities.includes(p) }"
      @click="togglePriority(p)"
    >
      {{ p }}
    </button>
    <button
      type="button"
      class="filter-chip"
      :class="{ on: ddl === 'today' }"
      @click="setDdl(ddl === 'today' ? 'all' : 'today')"
    >
      今天
    </button>
    <button
      type="button"
      class="filter-chip"
      :class="{ on: ddl === 'overdue' }"
      @click="setDdl(ddl === 'overdue' ? 'all' : 'overdue')"
    >
      已逾期
    </button>
    <button
      type="button"
      class="filter-toggle"
      :class="{ on: expanded }"
      @click="expanded = !expanded"
    >
      筛选 {{ expanded ? '▾' : '▸' }}
    </button>
    <button
      v-if="hasFilters"
      type="button"
      class="filter-clear"
      @click="clear"
    >
      清除
    </button>
  </div>

  <div v-if="expanded" class="filter-panel">
    <div class="filter-section">
      <div class="filter-section-title">优先级</div>
      <div class="filter-row">
        <button
          v-for="p in PRIORITIES"
          :key="p"
          type="button"
          class="filter-chip"
          :class="{ on: priorities.includes(p) }"
          @click="togglePriority(p)"
        >
          {{ p }}
        </button>
      </div>
    </div>

    <div class="filter-section">
      <div class="filter-section-title">状态</div>
      <div class="filter-row">
        <button
          v-for="s in STATUSES"
          :key="s.value"
          type="button"
          class="filter-chip"
          :class="{ on: statuses.includes(s.value) }"
          @click="toggleStatus(s.value)"
        >
          {{ s.label }}
        </button>
      </div>
    </div>

    <div class="filter-section">
      <div class="filter-section-title">截止时间</div>
      <div class="filter-row">
        <button
          v-for="d in DDL_FILTERS"
          :key="d.value"
          type="button"
          class="filter-chip"
          :class="{ on: ddl === d.value }"
          @click="setDdl(d.value)"
        >
          {{ d.label }}
        </button>
      </div>
    </div>
  </div>
</template>
