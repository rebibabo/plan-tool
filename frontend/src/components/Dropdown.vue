<script setup>
import { ref, onMounted, onBeforeUnmount, computed, nextTick } from 'vue'

const props = defineProps({
  modelValue: { type: String, required: true },
  options: { type: Array, required: true }, // [{ value, label }]
})
const emit = defineEmits(['update:modelValue'])

const open = ref(false)
const root = ref(null)
const triggerRef = ref(null)
const menuId = `dd-menu-${Math.random().toString(36).slice(2, 9)}`

const activeIndex = computed(() => props.options.findIndex((o) => o.value === props.modelValue))

function pick(value) {
  emit('update:modelValue', value)
  open.value = false
  triggerRef.value?.focus()
}

function onDocClick(e) {
  if (root.value && !root.value.contains(e.target)) {
    open.value = false
  }
}

async function onKeydown(e) {
  if (e.key === 'Escape' && open.value) {
    e.preventDefault()
    e.stopPropagation()
    open.value = false
    triggerRef.value?.focus()
    return
  }
  if (!['ArrowDown', 'ArrowUp'].includes(e.key)) return
  e.preventDefault()
  const wasOpen = open.value
  open.value = true
  await nextTick()
  const items = [...root.value.querySelectorAll('.dd-item')]
  const current = items.indexOf(document.activeElement)
  const next = wasOpen && current !== -1
    ? current + (e.key === 'ArrowDown' ? 1 : -1)
    : activeIndex.value
  items[Math.max(0, Math.min(items.length - 1, next))]?.focus()
}

function onFocusOut(event) {
  if (!root.value.contains(event.relatedTarget)) open.value = false
}

onMounted(() => document.addEventListener('click', onDocClick, true))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick, true))
</script>

<template>
  <div ref="root" class="dropdown" :class="{ open }" @keydown="onKeydown" @focusout="onFocusOut">
    <button
      v-if="$slots.trigger"
      ref="triggerRef"
      class="dd-trigger-slot"
      type="button"
      :aria-expanded="open"
      aria-haspopup="listbox"
      :aria-controls="menuId"
      @click.stop="open = !open"
    >
      <slot name="trigger" :value="modelValue" />
    </button>
    <button
      v-else
      ref="triggerRef"
      class="dd-trigger"
      type="button"
      :aria-expanded="open"
      aria-haspopup="listbox"
      :aria-controls="menuId"
      @click.stop="open = !open"
    >
      <span>{{ options.find((o) => o.value === modelValue)?.label || modelValue }}</span>
      <svg class="dd-caret" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <path d="M2 3.5 L5 6.5 L8 3.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>
    <transition name="dd">
      <div
        v-if="open"
        :id="menuId"
        class="dd-menu"
        role="listbox"
      >
        <button
          v-for="o in options"
          :key="o.value"
          type="button"
          class="dd-item"
          :class="{ on: o.value === modelValue }"
          role="option"
          :aria-selected="o.value === modelValue"
          @click="pick(o.value)"
        >
          {{ o.label }}
        </button>
      </div>
    </transition>
  </div>
</template>
