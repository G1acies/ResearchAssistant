import { createBrowserRouter, useNavigate } from 'react-router-dom'
import { MessageSquareDashed } from 'lucide-react'
import { ChatView } from '@/components/chat/chat-view'
import { AppShell } from '@/components/layout/app-shell'
import { Button } from '@/components/ui/button'
import { PaperLibraryView } from '@/features/papers/paper-library-view'
import { PaperReaderView } from '@/features/papers/paper-reader-view'

function NotFoundPage() {
  const navigate = useNavigate()
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
      <div className="flex size-12 items-center justify-center rounded-2xl border border-border/60 bg-card/50 text-muted-foreground/60">
        <MessageSquareDashed className="size-5" />
      </div>
      <h1 className="mt-3 text-[15px] font-semibold">页面不存在</h1>
      <p className="mt-1.5 text-[11.5px] text-muted-foreground/65">
        返回对话区继续你的研究。
      </p>
      <Button size="sm" className="mt-4" onClick={() => navigate('/')}>
        返回对话
      </Button>
    </div>
  )
}

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppShell />,
    children: [
      { index: true, element: <ChatView /> },
      { path: 'c/:conversationId', element: <ChatView /> },
      { path: 'papers', element: <PaperLibraryView /> },
      { path: 'papers/:paperId', element: <PaperReaderView /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
])
