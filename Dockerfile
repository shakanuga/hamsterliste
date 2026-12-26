FROM python:3.13-alpine
WORKDIR /app
COPY app.py pdf.py katalog.txt ./
COPY static ./static
RUN mkdir /data && chown 99:100 /data
USER 99:100
VOLUME /data
EXPOSE 8080
CMD ["python", "-u", "app.py"]
