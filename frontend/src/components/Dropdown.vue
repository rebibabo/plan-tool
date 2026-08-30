<script setup>
import { ref, onMounted, onBeforeUnmount, computed } from 'vue'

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

function onKeydown(e) {
  if (!open.value) {
    if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      open.value = true
    }
    return
  }

  if (e.key === 'Escape') {
    e.preventDefault()
    open.value = false
    triggerRef.value?.focus()
    return
  }

  if (e.key === 'ArrowDown') {
    e.preventDefault()
    const next = Math.min(activeIndex.value + 1, props.options.length - 1)
    focusItem(next)
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    const prev = Math.max(activeIndex.value - 1, 0)
    focusItem(prev)
  } else if (e.key === 'Enter') {
    e.preventDefault()
    const focused = root.value?.querySelector('.dd-item:focus')
    if (focused) {
      focused.click()
    } else if (activeIndex.value >= 0) {
      pick(props.options[activeIndex.value].value)
    }
  }
}

function focusItem(index) {
  const items = root.value?.querySelectorAll('.dd-item')
  items?.[index]?.focus()
}

onMounted(() => document.addEventListener('click', onDocClick, true))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick, true))
</script>

<template>
  <div ref="root" class="dropdown" :class="{ open }">
    <button
      v-if="$slots.trigger"
      ref="triggerRef"
      class="dd-trigger-slot"
      type="button"
      :aria-expanded="open"
      aria-haspopup="listbox"
      :aria-controls="menuId"
      @click.stop="open = !open"
      @keydown="onKeydown"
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
      @keydown="onKeydown"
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
        :aria-activedescendant="`dd-item-${modelValue}`"
      >
        <button
          v-for="o in options"
          :id="`dd-item-${o.value}`"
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
