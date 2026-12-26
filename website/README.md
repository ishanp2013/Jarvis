# The Jarvis website

The source of https://ishanp2013.github.io/Jarvis/

One 3D scene that you scroll through: a desk at night, out of the window, and into the morning.

## Change it

```
npm install
node build.mjs --dev
python -m http.server 5190 --directory dist
```

Then open http://localhost:5190. `node build.mjs` makes the small version for publishing. The finished site is the `dist` folder, which lives on the `gh-pages` branch.

- `index.html` and `style.css`: the words and the layout
- `src/main.js`: the camera's journey and scrolling
- `src/room.js`: the room, laptop, books, pages and shield
- `src/orb.js`: Jarvis himself
- `src/city.js`: the city, the sky and the phone
- `src/ui.js`: search, buttons and the model picker

If someone's device can't show 3D, or they asked for less motion, they get the same page without the 3D scene.

## Credits

- 3D models and textures: [Poly Haven](https://polyhaven.com), CC0. metal_office_desk, desk_lamp_arm_01, mid_century_lounge_chair, gamepad, gaming_console, book_encyclopedia_set_01, alarm_clock_01, potted_plant_02, potted_plant_04, stationery_supplies, boombox, steel_frame_shelves_03, television_02, modern_ceiling_lamp_01, binder_notebook, herringbone_parquet, painted_plaster_wall
- Typeface: Saira, SIL Open Font License (`public/saira-OFL.txt`)
- [three.js](https://threejs.org), [GSAP](https://gsap.com) and [Lenis](https://lenis.dev)
