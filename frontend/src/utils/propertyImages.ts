const LOCAL_IMAGE_POOLS: Record<string, readonly string[]> = {
  Apartment: [
    "/images/properties/apt-1.jpg",
    "/images/properties/apt-2.jpg",
    "/images/properties/apt-3.jpg",
    "/images/properties/apt-4.jpg",
    "/images/properties/apt-5.jpg",
    "/images/properties/apt-6.jpg",
  ],
  Studio: [
    "/images/properties/studio-1.jpg",
    "/images/properties/studio-2.jpg",
    "/images/properties/studio-3.jpg",
    "/images/properties/studio-4.jpg",
    "/images/properties/studio-5.jpg",
    "/images/properties/studio-6.jpg",
  ],
  Townhouse: [
    "/images/properties/townhouse-1.jpg",
    "/images/properties/townhouse-2.jpg",
    "/images/properties/townhouse-3.jpg",
    "/images/properties/townhouse-4.jpg",
    "/images/properties/townhouse-5.jpg",
    "/images/properties/townhouse-6.jpg",
  ],
  Villa: [
    "/images/properties/villa-1.jpg",
    "/images/properties/villa-2.jpg",
    "/images/properties/villa-3.jpg",
    "/images/properties/villa-4.jpg",
    "/images/properties/villa-5.jpg",
    "/images/properties/villa-6.jpg",
  ],
};

function stableHash(input: string): number {
  let hash = 0;
  for (let i = 0; i < input.length; i += 1) {
    hash = (hash * 31 + input.charCodeAt(i)) >>> 0;
  }
  return hash;
}

export function resolvePropertyImage(
  propertyImage: string | null | undefined,
  propertyType: string,
  propertyId?: string,
): string {
  if (propertyImage && propertyImage.trim().length > 0) {
    return propertyImage;
  }
  const pool = LOCAL_IMAGE_POOLS[propertyType] ?? LOCAL_IMAGE_POOLS.Apartment;
  const key = propertyId ?? `${propertyType}-default`;
  return pool[stableHash(key) % pool.length];
}
