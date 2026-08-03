type BrandIconProps = { name: string; alt?: string; size?: number }

export default function BrandIcon({ name, alt = '', size = 22 }: BrandIconProps) {
  return <img src={`/icon-library/${name}.png`} alt={alt} aria-hidden={alt ? undefined : true}
    style={{ width: size, height: size, objectFit: 'contain', flex: '0 0 auto' }} />
}
