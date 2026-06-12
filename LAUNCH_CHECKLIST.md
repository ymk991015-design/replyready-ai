# ReplyReady AI Launch Checklist

## Product scope

- [x] First version is a copy-paste customer reply workspace.
- [x] No Shopify order access required.
- [x] No customer data sync.
- [x] AI API is optional and only receives merchant-entered support context.
- [x] Saved macros stay in browser local storage.
- [x] Users can generate, copy, insert, and save reply drafts.
- [x] AI generation uses only text manually entered by the merchant.
- [x] Template fallback works if the AI API key is missing.

## Shopify review strategy

- [ ] Keep selected app capabilities narrow.
- [ ] Do not select Payments, POS, Checkout, Sales Channel, or Online Store unless the app actually needs them.
- [ ] Prefer only Embedded app capability for the first version.
- [ ] If Shopify asks for sales channel requirements, submit as a regular embedded app.
- [ ] If Shopify asks for protected customer data, state that the first version does not access Shopify customer data.

## Required listing fields

- [ ] App name
- [ ] App icon
- [ ] App category
- [ ] Language
- [ ] App introduction
- [ ] App details
- [ ] 3-5 feature descriptions
- [ ] Feature image
- [ ] Screenshots
- [ ] Pricing plan
- [ ] App card subtitle
- [ ] Search terms
- [ ] Privacy policy URL
- [ ] Terms URL
- [ ] Support email
- [ ] App submission email
- [ ] Test instructions
- [ ] Demo screencast URL

## Required pages

- [x] App page: `index.html`
- [x] Privacy policy: `privacy.html`
- [x] Terms of service: `terms.html`
- [x] Listing draft: `SHOPIFY_LISTING_DRAFT.md`

## Manual checks before listing

- [ ] Open `index.html`.
- [ ] Click "Load sample inbox".
- [ ] Select each mock ticket.
- [ ] Click "Generate 3 drafts".
- [ ] Confirm generated replies sound natural.
- [ ] Click "Insert" and confirm the reply appears in the conversation.
- [ ] Click "Copy" and paste the reply somewhere.
- [ ] Click "Save" and confirm the saved macro count increases.
- [ ] Open `privacy.html`.
- [ ] Open `terms.html`.
- [ ] Check mobile layout width.
- [ ] Test with `DEEPSEEK_API_KEY` missing and confirm template fallback works.
- [ ] Test with `DEEPSEEK_API_KEY` configured and confirm AI drafts work.

## Next build choices

Choose one before turning this into a real Shopify app:

1. Stay copy-paste only for faster review and low permissions.
2. Add Shopify OAuth but still avoid order permissions.
3. Add order reading later with `read_orders`, after the core reply workflow is validated.

Recommended first launch path:

Stay copy-paste only, submit as a low-permission embedded app, and avoid order/customer permissions until there is user demand.
