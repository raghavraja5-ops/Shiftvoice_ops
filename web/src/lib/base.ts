/** Where the app is mounted, such as "/shift-cover/". Every address it asks for starts here. */
export const BASE = import.meta.env.BASE_URL
/** True on its own address, where there's no main board to go back to. */
export const ALONE = document.documentElement.dataset.alone !== undefined
