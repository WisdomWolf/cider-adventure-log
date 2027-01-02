// What's new, newest first. Add an entry (or add to today's) with every
// user-facing change; shown from the build date in the footer.
// `date` is the release day (YYYY-MM-DD); `items` are short, plain-English lines.

export const RELEASE_NOTES = [
  {
    date: "2027-01-02",
    items: [
      "Cider: tap Add to fridge to chill one at a time from what you have in stock (or all of them, from the menu). What's in the fridge gets its own section, with the Drink one button; for the rest, Drink one is in the menu.",
      "Cider can belong to a variety pack with one price. Pick the pack while adding or editing a flavor, or use Group as a variety pack in a cider's menu to group flavors you already have. Tick the flavors that are only sold in that pack, and it's noted on the cider itself.",
      "Add a whole variety pack at once from Add cider. On your wishlist it's a single card, and Purchased moves every flavor into stock together.",
      "Cider on your wishlist now has a Purchased button instead of Ordered, like whiskey.",
      "Wishlist items ask where to buy, rather than where you bought it.",
      "Photos of tall cans and bottles are no longer cut off at the top and bottom in your inventory.",
    ],
  },
  {
    date: "2026-12-29",
    items: [
      "Cider and whiskey now have an inventory and wishlist, like coffee. Count down your cans and bottles of cider, and keep a rough level for open whiskey.",
      "Share your inventory: invite someone in Settings, then choose who each coffee, cider or whiskey is shared with. You can share new items automatically.",
      "Two people can review the same cup of coffee: Log a cup offers any dose from the bag today that you haven't reviewed, whoever made it.",
      "Whiskey: tap Purchased to move a bottle from your wishlist into your inventory; there's no ordering step any more, and the wishlist doesn't ask where you bought it. Enter strength as proof and the ABV is worked out for you.",
      "Whiskey has an origin, an age, a list of styles to pick from, and features like Single Barrel or Cask Strength. Year and batch number now belong to each bottle, and a bottle can have its own proof if it differs.",
      "Editing a bag, cider or bottle now has a button to edit the drink itself: its name, photo and details. You can also add a photo while adding something new.",
      "Adding to your inventory remembers whether you last chose an existing item or a new one, separately for coffee, cider and whiskey.",
    ],
  },
  {
    date: "2026-12-25",
    items: [
      "Put your wishlist in your own order: drag a bag by the handle on its left, or use Move to top / Move to bottom in its menu.",
      "Tap a dose in a bag's dose history to change its time or amount.",
      "Going back from a coffee's details returns you to where you were in the list.",
    ],
  },
  {
    date: "2026-12-14",
    items: ["Open bags are sorted by most recent cup, so the bag you're using is on top."],
  },
  {
    date: "2026-12-13",
    items: [
      "Release notes: tap the build date at the bottom of the page to see what's changed.",
      "Stay signed in for 90 days instead of signing in again every time the app is closed.",
      "The app reopens on the tab you used last, such as Coffee › My bags.",
      "The app updates itself to the latest version when you open it.",
    ],
  },
  {
    date: "2026-12-11",
    items: ["Signing out and back in now picks up changes to your account's groups."],
  },
  {
    date: "2026-12-10",
    items: [
      "Send feedback: report a bug or suggest an idea from the speech-bubble button, with up to 3 screenshots. The Sent tab shows its status.",
      "Coffee bags, shop discounts and star ratings on bag cards are now your own. Choose whose ratings bag cards show in Settings.",
    ],
  },
  {
    date: "2026-12-09",
    items: [
      "New Cask & Cup icon.",
      "Bag cards show when you last logged a cup (just now, 2 hours ago, yesterday…).",
      "Tap a section heading on My bags to collapse or expand it.",
      "Tidier bag cards: shorter rest wording, no thaw date once opened, no days-off-roast on finished bags.",
    ],
  },
  {
    date: "2026-12-08",
    items: [
      "Coffee inventory: track bags under the Coffee tab, log cups from a bag, split and freeze portions, and undo status changes.",
      "Add a coffee from a shop link, or with the bookmarklet / iOS Shortcut.",
      "Buy links, shop discounts and the coffee's average rating on bag cards.",
      "Merge duplicate brands in Settings.",
    ],
  },
];

export const LATEST_RELEASE = RELEASE_NOTES[0]?.date || "";
