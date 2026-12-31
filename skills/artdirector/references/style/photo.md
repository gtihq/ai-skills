# Photos

Most professional social pieces are photo-led. A real photo, well treated, beats any amount of vector decoration. Art Director never generates images: photos come from the user or from free image banks.

## Getting photos

1. **Ask the user first** for product shots, portraits, logos, or event photos. Use them as given; do not alter people's faces.
2. **Search the free image banks** when the user has none and agrees. One command searches every bank that is ready:

   ```bash
   python3 <skill-dir>/scripts/photos/find_photos.py "smiling woman guitar" --aspect tall
   python3 <skill-dir>/scripts/photos/find_photos.py "fireworks" --type illustration
   python3 <skill-dir>/scripts/photos/find_photos.py "party popper" --type icon
   python3 <skill-dir>/scripts/photos/find_photos.py "smiling woman guitar" --download <scope.root>/downloads/photos
   ```

   The command prints candidates as JSON. With `--download` it also saves them and writes `credits.json` with creator, source, and license. Look at the pictures, pick, and record every one you use in `assets.json` inside `scope.stateDir`. `scope.root` comes from the `init` or `status` JSON and sits under `~/.gti/artdirector/`, so nothing lands in the user's project.
3. **Remove the background** when the composition needs a cutout. Trace the outline yourself first (see Photo collage below). When the user agrees to an AI tool for the cut, this runs a local segmentation model, not a generative one:

   ```bash
   python3 <skill-dir>/scripts/photos/remove_background.py <scope.root>/downloads/photos/portrait.jpg --install
   ```

   It writes `portrait-cutout.png` next to the source, trimmed to the subject. The first run downloads the model (about 170 MB); tell the user before running it. `--model birefnet-portrait` gives cleaner hair edges and downloads about 1 GB.

Put photos inside the project (next to the artwork or in its `assets/` folder) and reference them with relative paths. The studio and the exporter resolve relative paths from the artwork folder.

## Image banks

| Bank | Types | Needs | Credit in the caption |
|------|-------|-------|-----------------------|
| `wikimedia` (Wikimedia Commons) | Photo, illustration (SVG) | Nothing | Only with `--license by` or `by-sa` |
| `openverse` (Flickr, StockSnap, Rawpixel, NASA, museums) | Photo, illustration | Nothing, but only about 10 searches a day | Only with `--license by` or `by-sa` |
| `cleveland` (Cleveland Museum of Art) | Illustration: paintings, prints, objects | Nothing | No |
| `iconify` (open-source icon and emoji sets) | Icon (SVG) | Nothing | When `creditRequired` is true |
| `pexels` | Photo | Free key in `PEXELS_API_KEY` | No |
| `unsplash` | Photo | Free key in `UNSPLASH_ACCESS_KEY` | No |
| `pixabay` | Photo, illustration | Free key in `PIXABAY_API_KEY` | No |
| `freepik` (its API is now called Magnific) | Photo, illustration (vectors in a zip) | Key in `FREEPIK_API_KEY`, sold with a paid plan or credits | Yes, unless the user's paid plan removes it |

- **Read `creditRequired`:** when it is true, give the user the `credit` line for the caption at hand-over.
- **Missing keys are the user's step.** The script skips the bank and prints the page that issues the key. Tell the user once which banks are off and what each would add. Never create the account, ask for the key in the chat, or write it to a file: the user sets the environment variable and restarts the agent.
- **Pick by hand:** for a bank without a key, the script also prints its public search page. These free banks have no public API, so offer their pages when the search finds nothing good: [Burst](https://www.shopify.com/stock-photos), [StockSnap](https://stocksnap.io/) (CC0), and [Gratisography](https://gratisography.com/). The user downloads the picture and gives you the file. Do not script these sites.
- **Search like a designer:** use short English subjects ("sparkler hand night"), then try a synonym, a wider subject, and another type before you decide that nothing fits.
- **Avoid AI pictures:** the search leaves out the ones Pixabay and Freepik mark as AI. Reject any other candidate with garbled text, melted hands, or a plastic finish.

## Photo collage

Taking public-domain photos, cutting the subjects out cleanly, and arranging them like a Photoshop collage is allowed for professional work. It is one option, not the default: a request for a simple piece calls for one real photo and type, and a suggestion from the user about what is allowed is not a request to use it in the current piece. It is not generative: every pixel of the subject comes from a real photo, and you do the cutting. This includes photos of people in costume, such as fursuits and other furry photos, cosplay, and mascots, as long as the license is CC0 or public domain. For an event or a community, prefer photos of what its audience does and wears over generic party pictures.

Build the picture from real photos:

1. Search for each subject on its own (the person or character, the object, the background) and prefer sharp photos where the whole subject is visible.
2. Cut each subject out yourself: trace the outline point by point on the photo, then refine the edge. A round or straight object needs only a geometric mask. `remove_background.py` runs a local AI model that only separates the subject; tell the user so and use it only when they agree. Look at every cutout at full size: clean leftover background, holes, and cut-off ears, hands, or tails, or pick another photo.
3. Compose in planes: a photo or paper background, one large subject as the hero, smaller supporting cutouts, and type that passes behind or in front of them.
4. Make the pieces belong together: one light direction, one grade, one shadow style, and one edge style (`fx-cutout` or `fx-sticker`) for every cutout.

Do not redraw, repaint, or complete a subject. Keep the piece clearly a collage, never a fake photo of a real person at a place or an event where they were not.

## Treatments

| Treatment | Effect | When |
|-----------|--------|------|
| Full bleed with scrim | `fx-scrim-bottom` and friends | News, announcements, portraits with text below |
| Cutout with shadow | `fx-cutout` | Subject placed into a designed scene |
| Cutout with rim light | `fx-rim` | Dark subject on a dark scene |
| Duotone | `fx-duotone` | Unify any photo with the palette; events, education, music |
| Duotone cutout | `fx-duotone fx-duotone-cutout` | Tinted subject on a colored field |
| Halftone black and white | `fx-halftone` | Collage, zine, fashion, retro |
| Ghost duplicate | `fx-ghost`, or a larger duotone copy behind | Sports and music energy |
| Sticker | `fx-sticker` | Playful collage, creator brands |

## Grading and placement

- **Grade toward the palette:** desaturate slightly, add contrast, and push shadows toward the field color. A cool photo on a warm board looks pasted.
- **Fade, never cut:** when a photo meets a solid field, fade the edge with a mask or scrim. Hard crop lines betray a rectangle.
- **Crop with intent:** cut at the waist, the shoulders, or mid-object; let the subject touch or leave the frame edge.
- **Eyes on a third:** place the eyes in the upper third, off center.
- **Lift dark subjects:** in duotone, raise `--duo-brightness` (1.2 to 1.5) so faces do not sink into the dark color.
- **Drop backgrounds without a cutout:** a photo on a white backdrop can sit on a colored field with `mix-blend-mode: multiply`; a photo on a black backdrop can use `screen`.
- **Resolution:** a subject that fills most of a 1080 px board needs a source at least 1000 px on that side. Upscaled cutouts look soft; hide softness with grain or a duotone, or use the photo smaller.
