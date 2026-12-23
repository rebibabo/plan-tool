export function startOfDay(d) {
  const x = new Date(d)
  x.setHours(0, 0, 0, 0)
  return x
}

export function addDays(d, n) {
  const x = new Date(d)
  x.setDate(x.getDate() + n)
  return x
}

export function weekStart(d) {
  return addDays(startOfDay(d), -((d.getDay() + 6) % 7))
}

export function dayKey(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function listDate(task) {
  return task.status === 'done' && task.completedAt ? task.completedAt : task.createdAt
}

// 进行中任务没有截止时间时按创建日展示，不虚构截止日期。
export function calendarDate(task) {
  if (task.status === 'done' && task.completedAt) return task.completedAt
  return task.ddl || (task.status === 'doing' ? task.createdAt : null)
}
