export default function UserAvatar({ user, size = 32 }) {
  const safeUser = user || { name: 'User', avatar_color: '#3B82F6' };
  const initials = (safeUser.name || 'U')
    .split(' ')
    .filter(Boolean)
    .map(w => w[0])
    .join('')
    .toUpperCase()
    .slice(0, 2) || 'U';
  return (
    <div
      className="avatar"
      style={{
        width: size,
        height: size,
        background: safeUser.avatar_color || '#3B82F6',
        fontSize: size * 0.38,
      }}
    >
      {initials}
    </div>
  );
}
