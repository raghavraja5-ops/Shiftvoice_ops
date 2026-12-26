import { ArrowsClockwiseIcon, CalendarDotsIcon, CookingPotIcon, HouseIcon, MicrophoneStageIcon, NotePencilIcon, PhoneIcon, SlidersHorizontalIcon, TruckIcon, UsersThreeIcon, WalletIcon, type Icon } from '@phosphor-icons/react'

export interface Page { to: string; name: string; Icon: Icon }
/** Every page an owner or manager has. The same page shows each of them only what their account allows. */
export const PAGES: Page[] = [
  { to: '/', name: 'Home', Icon: HouseIcon }, { to: '/schedule', name: 'Schedule', Icon: CalendarDotsIcon },
  { to: '/kitchen', name: 'Kitchen', Icon: CookingPotIcon }, { to: '/deliveries', name: 'Deliveries', Icon: TruckIcon }, { to: '/handover', name: 'Handover', Icon: NotePencilIcon },
  { to: '/workflows', name: 'Workflows', Icon: ArrowsClockwiseIcon }, { to: '/studio', name: 'Content Studio', Icon: MicrophoneStageIcon }, { to: '/calls', name: 'Calls', Icon: PhoneIcon },
  { to: '/pay', name: 'Pay', Icon: WalletIcon }, { to: '/team', name: 'Team', Icon: UsersThreeIcon }, { to: '/limits', name: 'Limits', Icon: SlidersHorizontalIcon },
]
/** On a phone these three sit in the bar, and the rest are under More. */
export const BAR = PAGES.filter(p => ['/', '/schedule', '/kitchen'].includes(p.to)), MORE = PAGES.filter(p => !BAR.includes(p))
