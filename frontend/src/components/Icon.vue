<script setup>
defineProps({ name: { type: String, required: true }, size: { type: Number, default: 18 } })

const paths = {
  list: 'M3 6l1.5 1.5L7 4.5M10 6h11M3 12l1.5 1.5L7 10.5M10 12h11M3 18l1.5 1.5L7 16.5M10 18h11',
  calendar: 'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM7 3v4m10-4v4M3 10h18M8 14h1m3 0h1m3 0h.1M8 17h1m3 0h1',
  report: 'M4 3v16a2 2 0 0 0 2 2h15M9 16v-5m5 5V5m5 11V8',
  left: 'm15 6-6 6 6 6',
  right: 'm9 6 6 6-6 6',
  down: 'm6 9 6 6 6-6',
  plus: 'M12 5v14M5 12h14',
  search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0Zm-2 5.5 5 5',
  filter: 'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Zm7 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Z',
  edit: 'M15 5l4 4M4 20l4.7-1L21 6.7 17.3 3 5 15.3 4 20ZM13 20h8',
  goal: 'M21 11a9 9 0 1 1-8-8m4 9a5 5 0 1 1-5-5m0 5 5-5m0 0V4l3-3v3h3l-3 3h-3Z',
  flag: 'M5 21V4c5-4 9 4 15 0v10c-6 4-10-4-15 0',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3.5 2',
  note: 'M5 3h14a1 1 0 0 1 1 1v11l-6 6H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm9 18v-6h6M8 8h8m-8 4h5',
  check: 'M5 12l4 4L19 6',
  undo: 'm8 5-5 5 5 5M4 10h10a6 6 0 0 1 6 6v2',
  redo: 'm16 5 5 5-5 5m4-5H10a6 6 0 0 0-6 6v2',
}
</script>

<template>
  <svg class="icon" :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path :d="paths[name]" />
  </svg>
</template>
