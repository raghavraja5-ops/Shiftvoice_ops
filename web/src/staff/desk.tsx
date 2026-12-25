import { Redirect, Route, Switch } from 'wouter'
import { useSession } from '@/lib/session'
import { AskPage } from './ask'
import { Shell } from './shell'
import { StockPage } from './stock'
import { TeamPage } from './team'
import { TodayPage } from './today'

/** Everyone except the cook. */
export function Desk({ leave }: { leave: () => void }) {
  const { d } = useSession()
  return (
    <Shell leave={leave}>
      <Switch>
        <Route path="/" component={TodayPage} />
        <Route path="/stock" component={StockPage} />
        <Route path="/ask" component={AskPage} />
        {d.can.includes('team.manage') && <Route path="/team" component={TeamPage} />}
        <Route><Redirect to="/" replace /></Route>
      </Switch>
    </Shell>
  )
}
