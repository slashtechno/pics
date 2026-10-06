/** A photo nobody rated counts as this many stars when ordering and filtering (the screen still shows no stars).
 *  The server orders and exports with the same number: `UNRATED_STARS` in server/src/pics/hub/photos/models.py. */
export const UNRATED_STARS = 3;

export const stars = (photo: { rating: number }) => photo.rating || UNRATED_STARS;
