import { Route, Switch } from 'wouter'
import { CallsPage } from './calls'
import { HomePage } from './home'
import { HandoverPage } from './handover'
import { DeliveriesPage, KitchenPage } from './kitchen'
import { PayPage } from './pay'
import { SchedulePage } from './schedule'
import { Shell } from './shell'
import { StudioPage } from './studio'
import { LimitsPage, TeamPage } from './team'
import { WorkflowsPage } from './workflows'

export default function Lead({ leave }: { leave: () => void }) {
  return <Shell leave={leave}><Switch>
    <Route path="/schedule" component={SchedulePage} /><Route path="/kitchen" component={KitchenPage} /><Route path="/deliveries" component={DeliveriesPage} /><Route path="/handover" component={HandoverPage} />
    <Route path="/pay" component={PayPage} /><Route path="/workflows" component={WorkflowsPage} /><Route path="/studio" component={StudioPage} /><Route path="/calls" component={CallsPage} />
    <Route path="/team" component={TeamPage} /><Route path="/limits" component={LimitsPage} /><Route component={HomePage} />
  </Switch></Shell>
}
