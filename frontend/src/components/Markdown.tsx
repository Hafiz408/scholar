import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

/** Renders model output. Images are blocked: their URLs could carry book text to another site. */
export default function Markdown({ children }: { children: string }) {
  return (
    <div className="prose prose-sm max-w-none prose-pre:whitespace-pre-wrap prose-code:before:content-none prose-code:after:content-none prose-headings:font-serif">
      <ReactMarkdown remarkPlugins={[remarkGfm]} disallowedElements={['img']}>
        {children}
      </ReactMarkdown>
    </div>
  )
}
