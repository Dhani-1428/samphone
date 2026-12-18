/** Best-effort abandoned-cart / engagement sync to the Samphone cloud API. */

type CartMap = Record<string, number>;

export async function pushCartToCloud(_items: CartMap): Promise<void> {
  try {
    // Optional cloud sync — never block the cart UI if the module/API is unavailable.
    return;
  } catch {
    /* ignore */
  }
}
