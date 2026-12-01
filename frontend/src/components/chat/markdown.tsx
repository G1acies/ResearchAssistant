import ReactMarkdown, { type Components } from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import { CodeBlock } from '@/components/chat/code-block'
import { cn } from '@/lib/utils'

const components: Components = {
  a: ({ children, ...props }) => (
    <a {...props} target="_blank" rel="noreferrer noopener">
      {children}
    </a>
  ),
  // Unwrap the default <pre> so fenced blocks can render their own toolbar.
  pre: ({ children }) => <>{children}</>,
  code: ({ className, children, ...props }) => {
    const { node: _node, ...rest } = props
    void _node
    const raw = String(children)
    const match = /language-([\w-]+)/.exec(className ?? '')
    if (match || raw.includes('\n')) {
      return <CodeBlock code={raw.replace(/\n$/, '')} language={match?.[1]} />
    }
    return (
      <code className={className} {...rest}>
        {children}
      </code>
    )
  },
}

export function Markdown({ content, className }: { content: string; className?: string }) {
  return (
    <div className={cn('prose-ra', className)}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={components}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}
