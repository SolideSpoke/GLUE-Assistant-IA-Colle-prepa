import sqlite3
from typing import Optional, List, Tuple


class Memory:
    def __init__(self, db_path: str = 'users.db'):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
    
    def _create_tables(self):
        """Create database tables with proper foreign keys and indexes."""
        with self.conn:
            self.conn.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    level TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            self.conn.execute('''
                CREATE TABLE IF NOT EXISTS weaknesses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    subject TEXT NOT NULL,
                    topic TEXT,
                    weaknesses TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                )
            ''')
            
            self.conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_weaknesses_user_id 
                ON weaknesses(user_id)
            ''')
            
            self.conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_weaknesses_subject 
                ON weaknesses(subject)
            ''')
    
    def add_user(self, name: str, level: str) -> Optional[int]:
        """Add a new user and return their ID."""
        try:
            with self.conn:
                cursor = self.conn.execute(
                    'INSERT INTO users (name, level) VALUES (?, ?)',
                    (name, level)
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            print(f"User '{name}' already exists")
            return None
    
    def get_user(self, name: str) -> Optional[sqlite3.Row]:
        """Get user information by name."""
        cursor = self.conn.execute(
            'SELECT * FROM users WHERE name = ?',
            (name,)
        )
        return cursor.fetchone()
    
    def get_user_level(self, name: str) -> Optional[str]:
        """Get user level by name."""
        cursor = self.conn.execute(
            'SELECT level FROM users WHERE name = ?',
            (name,)
        )
        result = cursor.fetchone()
        return result['level'] if result else None
    
    def add_weakness(self, user_id: int, subject: str, topic: str, weakness: str) -> bool:
        """Add a weakness entry for a user."""
        try:
            with self.conn:
                self.conn.execute(
                    '''INSERT INTO weaknesses (user_id, subject, topic, weaknesses)
                       VALUES (?, ?, ?, ?)''',
                    (user_id, subject, topic, weakness)
                )
                return True
        except sqlite3.Error as e:
            print(f"Error adding weakness: {e}")
            return False

    def remove_weakness(self, user_id: int, subject: str, topic: str, weakness: str) -> bool:
        """Remove a specific weakness entry for a user."""
        try:
            with self.conn:
                self.conn.execute(
                    '''DELETE FROM weaknesses 
                       WHERE user_id = ? AND subject = ? AND topic = ? AND weaknesses = ?''',
                    (user_id, subject, topic, weakness)
                )
                return True
        except sqlite3.Error as e:
            print(f"Error removing weakness: {e}")
            return False
    
    def get_weaknesses(self, user_id: int, subject: Optional[str] = None, 
                      topic: Optional[str] = None) -> List[Tuple]:
        """Get weaknesses for a user with optional filters."""
        query = 'SELECT subject, topic, weaknesses FROM weaknesses WHERE user_id = ?'
        params = [user_id]
        
        if subject:
            query += ' AND subject = ?'
            params.append(subject)
        if topic:
            query += ' AND topic = ?'
            params.append(topic)
        
        cursor = self.conn.execute(query, params)
        return cursor.fetchall()
    
    def delete_user(self, name: str) -> bool:
        """Delete a user and their associated weaknesses."""
        try:
            with self.conn:
                user = self.get_user(name)
                if not user:
                    print(f"User '{name}' not found")
                    return False
                
                self.conn.execute('DELETE FROM users WHERE name = ?', (name,))
                return True
        except sqlite3.Error as e:
            print(f"Error deleting user: {e}")
            return False
    
    def clean_weaknesses(self, user_id: int) -> bool:
        """Delete all weaknesses for a user."""
        try:
            with self.conn:
                self.conn.execute('DELETE FROM weaknesses WHERE user_id = ?', (user_id,))
                return True
        except sqlite3.Error as e:
            print(f"Error cleaning weaknesses: {e}")
            return False
    
    def clean_all(self) -> bool:
        """Delete all users and weaknesses from the database."""
        try:
            with self.conn:
                self.conn.execute('DELETE FROM weaknesses')
                self.conn.execute('DELETE FROM users')
                return True
        except sqlite3.Error as e:
            print(f"Error cleaning database: {e}")
            return False

    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()


if __name__ == '__main__':
    with Memory('users.db') as db:
        user_id = db.add_user('Alice', 'Intermédiaire')
        
        if user_id:
            db.add_weakness(user_id, 'Math', 'Algèbre', 'Équations du second degré')    
            weaknesses = db.get_weaknesses(user_id, subject='Math')
            for w in weaknesses:
                print(f"Matière: {w['subject']}, Faiblesse: {w['weaknesses']}")