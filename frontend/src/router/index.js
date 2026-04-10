import { createRouter, createWebHashHistory } from 'vue-router'
import { useUserStore } from '@/stores/user'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('@/views/Login.vue') },
    {
      path: '/',
      component: () => import('@/layouts/MainLayout.vue'),
      children: [
        { path: '', name: 'home', component: () => import('@/views/Home.vue') },
        { path: 'project/new', name: 'projectNewTender', component: () => import('@/views/project/NewTender.vue') },
        { path: 'project/:id/view', name: 'projectView', component: () => import('@/views/project/ProjectDetailShell.vue') },
        { path: 'project/:id', name: 'projectEdit', component: () => import('@/views/project/ProjectDetailShell.vue') },
        { path: 'project/:id/purchase-apply', name: 'projectPurchaseApply', component: () => import('@/views/project/PurchaseApply.vue') },
        { path: 'project/:id/file/:kind', name: 'projectFile', component: () => import('@/views/project/files/FileShell.vue') },
      ],
    },
  ],
})

router.beforeEach(async (to) => {
  const userStore = useUserStore()
  await userStore.ensureSession()
  if (to.name !== 'login' && !userStore.isLoggedIn) return { name: 'login', query: { next: to.fullPath } }
  if (to.name === 'login' && userStore.isLoggedIn) return { name: 'home' }
})

export default router

