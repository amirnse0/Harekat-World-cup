# Use an official, lightweight Python runtime as a parent image
FROM python:3.11-slim

# Set the working directory inside the container
WORKDIR /app

# Copy the requirements file first to leverage Docker's caching mechanism
COPY requirements.txt .

# Install the dependencies safely without caching internet data (saves space)
RUN pip install --default-timeout=100 --no-cache-dir -r requirements.txt

# Copy the rest of your application code into the container
COPY . .

# Run the bot when the container launches
CMD ["python3", "main.py"]
