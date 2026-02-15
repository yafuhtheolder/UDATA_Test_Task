1. git clone 
2. docker compose up --build
3. docker compose ps(for check)
4. python demo.py

command for check postgres: ```docker compose exec postgres psql -U postgres -d auction -c "SELECT id,title,current_price,current_bidder,status,ends_at FROM lots;"```

