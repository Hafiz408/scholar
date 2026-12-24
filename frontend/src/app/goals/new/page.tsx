import GoalForm from '@/components/GoalForm'
import { PageHeader } from '@/components/ui'

export default function NewGoalPage() {
  return (
    <div className="page max-w-2xl">
      <PageHeader title="New study goal" breadcrumbs={[{ label: 'Goals', href: '/goals' }, { label: 'New' }]} />
      <GoalForm />
    </div>
  )
}
