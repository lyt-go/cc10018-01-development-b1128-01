import { createRouter, createWebHistory } from 'vue-router'

import EvidenceWorkbench from '@/views/EvidenceWorkbench.vue'
import Overview from '@/views/Overview.vue'
import PipelineView from '@/views/PipelineView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/pipeline', name: 'pipeline', component: PipelineView },
    // 静态路径必须排在 /:moduleKey 之前，否则会被模块详情抢先匹配。
    { path: '/evidence', name: 'evidence', component: EvidenceWorkbench },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
