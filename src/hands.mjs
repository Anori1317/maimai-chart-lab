import { planArc } from './assign.mjs'

// Keep the original sparse-touch entry point. The endpoint scenario is separate.
export function candidates(chart,branch,targets) {
  return planArc(chart,branch,targets,false)
}
