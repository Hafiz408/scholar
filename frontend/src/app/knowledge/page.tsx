import KnowledgeUpload from '@/components/KnowledgeUpload'
import { PageHeader } from '@/components/ui'

export default function KnowledgePage() {
  return (
    <div className="page max-w-2xl">
      <PageHeader title="Your books" subtitle="Scholar teaches and answers only from what you add here." />
      <KnowledgeUpload />
    </div>
  )
}
