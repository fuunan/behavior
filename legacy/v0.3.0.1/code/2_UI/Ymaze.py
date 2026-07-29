# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'YmazaxXKIJF.ui'
##
## Created by: Qt User Interface Compiler version 6.8.0
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,QRectF, QSizeF,
    QSize, QTime, QUrl, Qt,QPointF)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,QPen,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPainterPath,
    QPalette, QPixmap, QRadialGradient, QTransform,QPolygonF)
from PySide6.QtWidgets import (QApplication, QGraphicsView,QGraphicsScene, QLabel, QMainWindow,
    QMenuBar, QPushButton, QSizePolicy, QStatusBar,QGraphicsEllipseItem,
    QTextEdit, QWidget, QFileDialog,QMessageBox, QGraphicsLineItem,QGraphicsEllipseItem,
    QGraphicsPathItem,
    QGraphicsRectItem,QGraphicsPolygonItem,QGraphicsPixmapItem)
import sys,os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter
from io import BytesIO
import math
from matplotlib.ticker import MaxNLocator
from matplotlib.collections import LineCollection
import matplotlib.patches as mpatches

class Ui_Y_maze(object):
    def setupUi(self, Y_maze):
        if not Y_maze.objectName():
            Y_maze.setObjectName(u"Y_maze")
        Y_maze.setEnabled(True)
        Y_maze.resize(1106, 613)
        self.centralwidget = QWidget(Y_maze)
        self.centralwidget.setObjectName(u"centralwidget")
        self.Chose_pic = QPushButton(self.centralwidget)
        self.Chose_pic.setObjectName(u"Chose_pic")
        self.Chose_pic.setGeometry(QRect(970, 40, 120, 31))
        font = QFont()
        font.setFamilies([u"Arial"])
        font.setPointSize(12)
        self.Chose_pic.setFont(font)
        self.load_pic = QPushButton(self.centralwidget)
        self.load_pic.setObjectName(u"load_pic")
        self.load_pic.setGeometry(QRect(970, 80, 120, 31))
        self.load_pic.setFont(font)
        self.pic_path = QTextEdit(self.centralwidget)
        self.pic_path.setObjectName(u"pic_path")
        self.pic_path.setGeometry(QRect(703, 40, 261, 31))
        self.pic_name = QTextEdit(self.centralwidget)
        self.pic_name.setObjectName(u"pic_name")
        self.pic_name.setGeometry(QRect(700, 80, 261, 31))
        self.draw_line = QPushButton(self.centralwidget)
        self.draw_line.setObjectName(u"draw_line")
        self.draw_line.setGeometry(QRect(700, 160, 120, 40))
        self.draw_line.setFont(font)
        self.scale = QTextEdit(self.centralwidget)
        self.scale.setObjectName(u"scale")
        self.scale.setGeometry(QRect(830, 160, 51, 41))
        self.comfirm_scale = QPushButton(self.centralwidget)
        self.comfirm_scale.setObjectName(u"comfirm_scale")
        self.comfirm_scale.setGeometry(QRect(900, 160, 120, 40))
        self.comfirm_scale.setFont(font)
        self.comfirm_scale.setIconSize(QSize(40, 16))
        self.Export_csv = QPushButton(self.centralwidget)
        self.Export_csv.setObjectName(u"Export_csv")
        self.Export_csv.setGeometry(QRect(970, 470, 121, 41))
        self.Export_csv.setFont(font)
        self.Export_csv.setIconSize(QSize(40, 16))
        self.draw_route = QPushButton(self.centralwidget)
        self.draw_route.setObjectName(u"draw_route")
        self.draw_route.setGeometry(QRect(700, 430, 120, 40))
        self.draw_route.setFont(font)
        self.heatmap = QPushButton(self.centralwidget)
        self.heatmap.setObjectName(u"heatmap")
        self.heatmap.setGeometry(QRect(839, 430, 121, 40))
        self.heatmap.setFont(font)
        self.heatmap.setIconSize(QSize(40, 16))
        self.csv_path = QTextEdit(self.centralwidget)
        self.csv_path.setObjectName(u"csv_path")
        self.csv_path.setGeometry(QRect(700, 310, 261, 31))
        self.load_csv = QPushButton(self.centralwidget)
        self.load_csv.setObjectName(u"load_csv")
        self.load_csv.setGeometry(QRect(970, 310, 120, 31))
        self.load_csv.setFont(font)
        self.area_B = QPushButton(self.centralwidget)
        self.area_B.setObjectName(u"area_B")
        self.area_B.setGeometry(QRect(810, 240, 81, 40))
        self.area_B.setFont(font)
        self.area_B.setIconSize(QSize(40, 16))
        self.area_A = QPushButton(self.centralwidget)
        self.area_A.setObjectName(u"area_A")
        self.area_A.setGeometry(QRect(700, 240, 101, 40))
        self.area_A.setFont(font)
        self.ratio = QTextEdit(self.centralwidget)
        self.ratio.setObjectName(u"ratio")
        self.ratio.setGeometry(QRect(1030, 160, 61, 41))
        self.label = QLabel(self.centralwidget)
        self.label.setObjectName(u"label")
        self.label.setGeometry(QRect(710, 10, 201, 31))
        font1 = QFont()
        font1.setFamilies([u"\u6977\u4f53"])
        font1.setPointSize(18)
        self.label.setFont(font1)
        self.label_2 = QLabel(self.centralwidget)
        self.label_2.setObjectName(u"label_2")
        self.label_2.setGeometry(QRect(700, 120, 201, 31))
        self.label_2.setFont(font1)
        self.label_3 = QLabel(self.centralwidget)
        self.label_3.setObjectName(u"label_3")
        self.label_3.setGeometry(QRect(700, 280, 201, 31))
        self.label_3.setFont(font1)
        self.graphicsView = QGraphicsView(self.centralwidget)
        self.graphicsView.setObjectName(u"graphicsView")
        self.graphicsView.setGeometry(QRect(20, 20, 640, 480))
        self.label_4 = QLabel(self.centralwidget)
        self.label_4.setObjectName(u"label_4")
        self.label_4.setGeometry(QRect(700, 210, 201, 31))
        self.label_4.setFont(font1)
        self.total_time = QTextEdit(self.centralwidget)
        self.total_time.setObjectName(u"total_time")
        self.total_time.setGeometry(QRect(900, 120, 51, 31))
        self.label_5 = QLabel(self.centralwidget)
        self.label_5.setObjectName(u"label_5")
        self.label_5.setGeometry(QRect(800, 120, 91, 31))
        font2 = QFont()
        font2.setFamilies([u"\u5b8b\u4f53"])
        font2.setPointSize(12)
        self.label_5.setFont(font2)
        self.pic_save_path = QTextEdit(self.centralwidget)
        self.pic_save_path.setObjectName(u"pic_save_path")
        self.pic_save_path.setGeometry(QRect(700, 350, 261, 31))
        self.pic_save_but = QPushButton(self.centralwidget)
        self.pic_save_but.setObjectName(u"pic_save_but")
        self.pic_save_but.setGeometry(QRect(970, 350, 120, 31))
        self.pic_save_but.setFont(font)
        self.csv_save_path = QTextEdit(self.centralwidget)
        self.csv_save_path.setObjectName(u"csv_save_path")
        self.csv_save_path.setGeometry(QRect(700, 390, 261, 31))
        self.csv_save_but = QPushButton(self.centralwidget)
        self.csv_save_but.setObjectName(u"csv_save_but")
        self.csv_save_but.setGeometry(QRect(970, 390, 120, 31))
        self.csv_save_but.setFont(font)
        self.draw_route_save = QPushButton(self.centralwidget)
        self.draw_route_save.setObjectName(u"draw_route_save")
        self.draw_route_save.setGeometry(QRect(700, 470, 120, 40))
        self.draw_route_save.setFont(font)
        self.heatmap_save = QPushButton(self.centralwidget)
        self.heatmap_save.setObjectName(u"heatmap_save")
        self.heatmap_save.setGeometry(QRect(839, 470, 121, 40))
        self.heatmap_save.setFont(font)
        self.heatmap_save.setIconSize(QSize(40, 16))
        self.state = QLabel(self.centralwidget)
        self.state.setObjectName(u"state")
        self.state.setGeometry(QRect(870, 520, 201, 31))
        self.state.setFont(font)
        self.old_area = QPushButton(self.centralwidget)
        self.old_area.setObjectName(u"old_area")
        self.old_area.setGeometry(QRect(1000, 240, 101, 41))
        self.old_area.setFont(font)
        self.old_area.setIconSize(QSize(40, 16))
        self.area_C = QPushButton(self.centralwidget)
        self.area_C.setObjectName(u"area_C")
        self.area_C.setGeometry(QRect(900, 240, 71, 40))
        self.area_C.setFont(font)
        self.area_C.setIconSize(QSize(40, 16))
        self.plot_data = QPushButton(self.centralwidget)
        self.plot_data.setObjectName(u"plot_data")
        self.plot_data.setGeometry(QRect(970, 430, 121, 41))
        self.plot_data.setFont(font)
        self.plot_data.setIconSize(QSize(40, 16))
        Y_maze.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(Y_maze)
        self.menubar.setObjectName(u"menubar")
        self.menubar.setGeometry(QRect(0, 0, 1106, 33))
        Y_maze.setMenuBar(self.menubar)
        self.statusbar = QStatusBar(Y_maze)
        self.statusbar.setObjectName(u"statusbar")
        Y_maze.setStatusBar(self.statusbar)

        self.retranslateUi(Y_maze)

        QMetaObject.connectSlotsByName(Y_maze)
    # setupUi

    def retranslateUi(self, Y_maze):
        Y_maze.setWindowTitle(QCoreApplication.translate("Y_maze", u"MainWindow", None))
        self.Chose_pic.setText(QCoreApplication.translate("Y_maze", u"Chose pic", None))
        self.load_pic.setText(QCoreApplication.translate("Y_maze", u"load pic", None))
        self.draw_line.setText(QCoreApplication.translate("Y_maze", u"draw_bar", None))
        self.comfirm_scale.setText(QCoreApplication.translate("Y_maze", u"comfirm bar", None))
        self.Export_csv.setText(QCoreApplication.translate("Y_maze", u"export csv", None))
        self.draw_route.setText(QCoreApplication.translate("Y_maze", u"draw route", None))
        self.heatmap.setText(QCoreApplication.translate("Y_maze", u"heatmap", None))
        self.load_csv.setText(QCoreApplication.translate("Y_maze", u"Raw csv path", None))
        self.area_B.setText(QCoreApplication.translate("Y_maze", u"area B", None))
        self.area_A.setText(QCoreApplication.translate("Y_maze", u"area A", None))
        self.label.setText(QCoreApplication.translate("Y_maze", u"\u80cc\u666f", None))
        self.label_2.setText(QCoreApplication.translate("Y_maze", u"\u77eb\u6b63", None))
        self.label_3.setText(QCoreApplication.translate("Y_maze", u"\u6570\u636e\u5206\u6790", None))
        self.label_4.setText(QCoreApplication.translate("Y_maze", u"\u753b\u533a\u57df", None))
        self.label_5.setText(QCoreApplication.translate("Y_maze", u"\u5b9e\u9a8c\u603b\u65f6\u95f4", None))
        self.pic_save_but.setText(QCoreApplication.translate("Y_maze", u"Pic save path", None))
        self.csv_save_but.setText(QCoreApplication.translate("Y_maze", u"Csv save path", None))
        self.draw_route_save.setText(QCoreApplication.translate("Y_maze", u"export route", None))
        self.heatmap_save.setText(QCoreApplication.translate("Y_maze", u"export map", None))
        self.state.setText(QCoreApplication.translate("Y_maze", u"states", None))
        self.old_area.setText(QCoreApplication.translate("Y_maze", u"Old area", None))
        self.area_C.setText(QCoreApplication.translate("Y_maze", u"area C", None))
        self.plot_data.setText(QCoreApplication.translate("Y_maze", u"plot", None))
    # retranslateUi




class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        # 创建Ui_MainWindow的实例
        self.ui = Ui_Y_maze()
        # 设置UI
        self.ui.setupUi(self)

        # 初始化图形场景
        self.scene = QGraphicsScene(self)
        self.scene_heatmap = QGraphicsScene(self)
        self.scene_data = QGraphicsScene(self)
        self.ui.graphicsView.setScene(self.scene)

        # 初始化图片文件路径
        self.imgfile = None

        self.start_point = None
        self.line_item = None
        self.drawing = False  # 标记当前是否处于绘制状态

        self.triangle_area_A_points = []  # 存储四个点
        self.triangle_area_A = None
        self.drawing_area_A_state = False
        self.triangle_height_line_A = None

        self.triangle_area_B_points = []  # 存储四个点
        self.triangle_area_B = None
        self.drawing_area_B_state = False
        self.triangle_height_line_B = None

        self.triangle_area_C_points = []  # 存储四个点
        self.triangle_area_C = None
        self.drawing_area_C_state = False
        self.triangle_height_line_C = None

        # 假设 self.ui.graphicsView 和 scene 已经初始化
        # self.ui.graphicsView.setScene(self.scene)
        
        # 连接按钮，用于开始绘制矩形
        # self.ui.draw_route.clicked.connect(self.load_draw_csv_start)
        # self.ui.Export_csv.clicked.connect(self.export_data_start)

        # self.ui.social_area.clicked.connect(self.drawing_area_A)
        # self.ui.novel_area.clicked.connect(self.drawing_novel_circle) 
        self.ui.area_A.clicked.connect(self.drawing_area_A)
        self.ui.area_B.clicked.connect(self.drawing_area_B)
        self.ui.area_C.clicked.connect(self.drawing_area_C)

        self.ui.Chose_pic.clicked.connect(self.browse_image)
        self.ui.load_pic.clicked.connect(self.load_image)
        self.ui.draw_line.clicked.connect(self.start_drawing)
        self.ui.comfirm_scale.clicked.connect(self.calculate_line_length)
        self.ui.load_csv.clicked.connect(self.open_csv_path)
        self.ui.draw_route.clicked.connect(self.load_draw_csv)
        self.ui.heatmap.clicked.connect(self.draw_heatmap)
        self.ui.plot_data.clicked.connect(self.plot_data)
        self.ui.Export_csv.clicked.connect(self.export_data)
        self.ui.heatmap_save.clicked.connect(self.save_heatmap)
        self.ui.draw_route_save.clicked.connect(self.save_route)
        self.ui.pic_save_but.clicked.connect(self.open_pic_save_path)
        self.ui.csv_save_but.clicked.connect(self.open_csv_save_path)
        self.ui.state.setStyleSheet("color: red;")
        self.ui.old_area.clicked.connect(self.load_old_area)
        self.ui.total_time.setPlainText("10")
        self.ui.scale.setPlainText("25")

        # self.ui.draw_route.clicked.connect(self.load_draw_csv_start)
    
        # 将自定义的鼠标点击事件处理器绑定到 graphicsView
        

    def browse_image(self):
        # Open file dialog to select an image
        if not self.ui.pic_path.toPlainText().strip():
            default_path = "Y:"
        else:
            default_path = self.ui.pic_path.toPlainText().strip()
        imgfiles, _ = QFileDialog.getOpenFileName(self, "Open Image File",default_path, "Images (*.png *.jpg *.jpeg *.bmp *.gif)")
        if imgfiles:
            # 分离路径和文件名
            directory, filename = os.path.split(imgfiles)
            self.ui.pic_path.setText(directory)
            self.ui.pic_name.setText(filename)
            self.ID = filename.split(".")[0]
            self.imgfile = os.path.join(directory,filename)

    def load_image(self):
        # Load the image from the provided path
        if self.imgfile:
            self.pixmap = QPixmap(self.imgfile)
            # print(f"Loading image: {self.imgfile}, Is Null: {self.pixmap.isNull()}")
            if not self.pixmap.isNull():  # Check if the pixmap is valid
                if self.triangle_area_A is not None:
                    self.scene.removeItem(self.triangle_area_A)
                    self.scene.removeItem(self.triangle_height_line_A)
                if self.triangle_area_B is not None:
                    self.scene.removeItem(self.triangle_area_B)
                    self.scene.removeItem(self.triangle_height_line_B) 
                if self.triangle_area_C is not None:
                    self.scene.removeItem(self.triangle_area_C)
                    self.scene.removeItem(self.triangle_height_line_C)


                self.scene.clear()  # Clear the previous items in the scene
                self.scene.addPixmap(self.pixmap)  # Add the new pixmap to the scene
                self.ui.graphicsView.setScene(self.scene)
                self.ui.graphicsView.setSceneRect(self.pixmap.rect())  # Adjust the scene rectangle to the pixmap size
            else:
                QMessageBox.warning(self, "Error", "无法加载图像，请检查文件格式。")
        else:
            QMessageBox.warning(self, "Error", "没有选择任何图像文件。")

    def start_drawing(self):
        self.ui.draw_line.setStyleSheet("color: red;")
        self.ui.graphicsView.setCursor(Qt.CrossCursor)
        # 切换绘制状态
        self.drawing = not self.drawing
        if self.drawing:
            self.start_point = None  # 重置起点
            self.line_item = None  # 清空当前线段
            self.ui.graphicsView.setMouseTracking(True)  # 开启鼠标追踪
            self.ui.graphicsView.mousePressEvent = self.mouse_press_event  # 绑定鼠标按下事件
        else:
            self.ui.graphicsView.setMouseTracking(False)  # 关闭鼠标追踪
            self.ui.graphicsView.mousePressEvent = None  # 清除事件绑定

    def mouse_press_event(self, event):
        # 处理鼠标点击事件
        if event.button() == Qt.LeftButton and self.drawing:
            global_pos = event.globalPosition().toPoint()  # 获取全局坐标
            view_pos = self.ui.graphicsView.mapFromGlobal(global_pos)  # 转换为视图坐标
            pos = self.ui.graphicsView.mapToScene(view_pos)  # 转换为场景坐标

            if self.start_point is None:
                
                # 设置起点
                self.start_point = pos
                self.line_item = QGraphicsLineItem()  # 初始化线段
                self.line_item.setPen(QPen(Qt.red, 2))  # 设置线段颜色和宽度
                self.scene.addItem(self.line_item)  # 将线段添加到场景
            else:
                # 设置终点并更新线段
        
                self.line_item.setLine(self.start_point.x(), self.start_point.y(), pos.x(), pos.y())
                self.ui.draw_line.setStyleSheet("color: gray;")
                self.start = self.start_point
                self.end = pos
                self.start_point = None
                self.drawing = False
                self.ui.graphicsView.setCursor(Qt.ArrowCursor)

    def calculate_line_length(self):
        try:
            length = int(self.ui.scale.toPlainText().strip())
        except:
            QMessageBox.information("please enter the line length")

        if self.start and self.end and length:
            line_pixel = ((self.start.x() - self.end.x()) ** 2 +
                                (self.start.y() - self.end.y()) ** 2) ** 0.5
            self.pixel2lenth = length/line_pixel
            formatted_pixel2lenth = f"{self.pixel2lenth:.2f}"
            self.ui.ratio.setText(formatted_pixel2lenth)
        
        if self.line_item in self.ui.graphicsView.scene().items():  # 检查线段是否存在
            self.ui.graphicsView.scene().removeItem(self.line_item)  # 从场景中移除线段

            self.line_item = None 

    def drawing_area_A(self):
   
        if self.triangle_area_A in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.triangle_area_A)  # 从场景中移除线段
            self.triangle_area_A = None
        if self.triangle_height_line_A in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.triangle_height_line_A)  # 从场景中移除线段
            self.triangle_height_line_A = None

        # 启用绘制模式
        self.ui.area_A.setStyleSheet("color: red;")
        self.drawing_area_A_state = True
        self.triangle_area_A_points.clear()  # 清空之前的点
        self.ui.graphicsView.setCursor(Qt.CrossCursor)

        # 绑定鼠标点击事件
        self.ui.graphicsView.mousePressEvent = self.area_A_handle_mouse_click

    def area_A_handle_mouse_click(self, event):
        # 检查是否启用绘制模式
        if self.drawing_area_A_state:
            # 将点击位置转换为场景坐标
            scene_pos = self.ui.graphicsView.mapToScene(event.position().toPoint())
            if event.button() == Qt.LeftButton:
                if self.start_point is None:
                    self.start_point = scene_pos
                else:
                    self.end_point = scene_pos
                    # self.create_ellipse()
                    # self.draw_area_A()
                    self.draw_area_A()

                    self.ui.graphicsView.setCursor(Qt.ArrowCursor)  # 恢复光标
                    # 解除鼠标事件绑定
                    self.ui.graphicsView.mousePressEvent = None
                
    def draw_area_A(self):
        if self.start_point and self.end_point:
            # === 核心：计算等边三角形的三个顶点 ===
            top_point = self.start_point
            bottom_point = self.end_point

            # 计算三角形顶点
            points = self.calculate_equilateral_triangle(top_point, bottom_point)

            # === 小三角形 ===
            triangle_polygon = QPolygonF(points)
            self.triangle_area_A = QGraphicsPolygonItem(triangle_polygon)

            pen = QPen(Qt.red)
            pen.setWidth(1)
            pen.setStyle(Qt.DashLine)  # 虚线样式（也可以不要）
            self.triangle_area_A.setPen(pen)
            self.triangle_area_A.setBrush(QColor(255, 0, 0, 2))

            self.scene.addItem(self.triangle_area_A)

            self.triangle_height_line_A = QGraphicsLineItem(
            top_point.x(), top_point.y(), bottom_point.x(), bottom_point.y()
            )
            pen_line = QPen(Qt.black)   # 红色线
            pen_line.setWidth(1)
            pen_line.setStyle(Qt.DashLine)  # 虚线样式（也可以不要）
            self.triangle_height_line_A.setPen(pen_line)

            self.scene.addItem(self.triangle_height_line_A)

            # 重置起点终点
            self.start_point = None
            self.end_point = None
            self.top_point_A = top_point
            self.bottom_point_A = bottom_point



            self.ui.area_A.setStyleSheet("color: black;")

    
    def drawing_area_B(self):
   
        if self.triangle_area_B in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.triangle_area_B)  # 从场景中移除线段
            self.triangle_area_B = None
        if self.triangle_height_line_B in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.triangle_height_line_B)
            self.triangle_height_line_B = None
 
        # 启用绘制模式
        self.ui.area_B.setStyleSheet("color: red;")
        self.drawing_area_B_state = True
        self.triangle_area_B_points.clear()  # 清空之前的点
        self.ui.graphicsView.setCursor(Qt.CrossCursor)

        # 绑定鼠标点击事件
        self.ui.graphicsView.mousePressEvent = self.area_B_handle_mouse_click

    def area_B_handle_mouse_click(self, event):
        # 检查是否启用绘制模式
        if self.drawing_area_B_state:
            # 将点击位置转换为场景坐标
            scene_pos = self.ui.graphicsView.mapToScene(event.position().toPoint())
            if event.button() == Qt.LeftButton:
                if self.start_point is None:
                    self.start_point = scene_pos
                else:
                    self.end_point = scene_pos
                    # self.create_ellipse()
                    # self.draw_area_B()
                    self.draw_area_B()

                    self.ui.graphicsView.setCursor(Qt.ArrowCursor)  # 恢复光标
                    # 解除鼠标事件绑定
                    self.ui.graphicsView.mousePressEvent = None
                
    def draw_area_B(self):
        if self.start_point and self.end_point:
            # === 核心：计算等边三角形的三个顶点 ===
            top_point = self.start_point
            bottom_point = self.end_point

            # 计算三角形顶点
            points = self.calculate_equilateral_triangle(top_point, bottom_point)

            # === 小三角形 ===
            triangle_polygon = QPolygonF(points)
            self.triangle_area_B = QGraphicsPolygonItem(triangle_polygon)

            pen = QPen(Qt.green)
            pen.setWidth(1)
            pen.setStyle(Qt.DashLine)  # 虚线样式（也可以不要）
            self.triangle_area_B.setPen(pen)
            self.triangle_area_B.setBrush(QColor(0, 255, 0, 1))

            self.scene.addItem(self.triangle_area_B)

            self.triangle_height_line_B = QGraphicsLineItem(
            top_point.x(), top_point.y(), bottom_point.x(), bottom_point.y()
            )

            pen_line = QPen(Qt.black)   # 红色线
            pen_line.setWidth(1)
            pen_line.setStyle(Qt.DashLine)  # 虚线样式（也可以不要）
            self.triangle_height_line_B.setPen(pen_line)

            self.scene.addItem(self.triangle_height_line_B)
            self.top_point_B = top_point
            self.bottom_point_B = bottom_point


            # 重置起点终点
            self.start_point = None
            self.end_point = None

            self.ui.area_B.setStyleSheet("color: black;")
    
    def drawing_area_C(self):
   
        if self.triangle_area_C in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.triangle_area_C)  # 从场景中移除线段
            self.triangle_area_C = None
        if self.triangle_height_line_C in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.triangle_height_line_C)
            self.triangle_height_line_C = None
 
        # 启用绘制模式
        self.ui.area_C.setStyleSheet("color: red;")
        self.drawing_area_C_state = True
        self.triangle_area_C_points.clear()  # 清空之前的点
        self.ui.graphicsView.setCursor(Qt.CrossCursor)

        # 绑定鼠标点击事件
        self.ui.graphicsView.mousePressEvent = self.area_C_handle_mouse_click

    def area_C_handle_mouse_click(self, event):
        # 检查是否启用绘制模式
        if self.drawing_area_C_state:
            # 将点击位置转换为场景坐标
            scene_pos = self.ui.graphicsView.mapToScene(event.position().toPoint())
            if event.button() == Qt.LeftButton:
                if self.start_point is None:
                    self.start_point = scene_pos
                else:
                    self.end_point = scene_pos
                    # self.create_ellipse()
                    # self.draw_area_C()
                    self.draw_area_C()

                    self.ui.graphicsView.setCursor(Qt.ArrowCursor)  # 恢复光标
                    # 解除鼠标事件绑定
                    self.ui.graphicsView.mousePressEvent = None
                
    def draw_area_C(self):
        if self.start_point and self.end_point:
            # === 核心：计算等边三角形的三个顶点 ===
            top_point = self.start_point
            bottom_point = self.end_point

            # 计算三角形顶点
            points = self.calculate_equilateral_triangle(top_point, bottom_point)

            # === 小三角形 ===
            triangle_polygon = QPolygonF(points)
            self.triangle_area_C = QGraphicsPolygonItem(triangle_polygon)
            pen = QPen(Qt.blue)
            pen.setWidth(1)
            pen.setStyle(Qt.DashLine)  # 虚线样式（也可以不要）
            self.triangle_area_C.setPen(pen)
            self.triangle_area_C.setBrush(QColor(0, 0, 255, 1))

            self.scene.addItem(self.triangle_area_C)

            self.triangle_height_line_C = QGraphicsLineItem(
            top_point.x(), top_point.y(), bottom_point.x(), bottom_point.y()
            )

            pen_line = QPen(Qt.black)   # 红色线
            pen_line.setWidth(1)
            pen_line.setStyle(Qt.DashLine)  # 虚线样式（也可以不要）
            self.triangle_height_line_C.setPen(pen_line)

            self.scene.addItem(self.triangle_height_line_C)
            self.top_point_C = top_point
            self.bottom_point_C = bottom_point

            # 重置起点终点
            self.start_point = None
            self.end_point = None

            self.ui.area_C.setStyleSheet("color: black;")


    def calculate_equilateral_triangle(self, top_point, bottom_point):
        # 计算高度
        dx = bottom_point.x() - top_point.x()
        dy = bottom_point.y() - top_point.y()
        h = math.hypot(dx, dy)

        # 计算底边的一半长
        half_base = h / math.sqrt(3)

        # 底边的方向是和高度线垂直的
        # 计算垂直方向的单位向量
        if dx == 0 and dy == 0:
            return [top_point, bottom_point, bottom_point]  # 两点重合的情况

        perp_dx = -dy
        perp_dy = dx

        length = math.hypot(perp_dx, perp_dy)
        perp_dx /= length
        perp_dy /= length

        # 底边的两个端点
        base_point1 = QPoint(
            int(bottom_point.x() + perp_dx * half_base),
            int(bottom_point.y() + perp_dy * half_base)
        )

        base_point2 = QPoint(
            int(bottom_point.x() - perp_dx * half_base),
            int(bottom_point.y() - perp_dy * half_base)
        )

        return [top_point, base_point1, base_point2]



       
    def load_old_area(self):
        self.scene.addItem(self.triangle_area_A)
        self.scene.addItem(self.triangle_height_line_A)
        self.scene.addItem(self.triangle_area_B)
        self.scene.addItem(self.triangle_height_line_B)
        self.scene.addItem(self.triangle_area_C)
        self.scene.addItem(self.triangle_height_line_C)

    
    def open_csv_path(self):

        if not self.ui.csv_path.toPlainText().strip():
            default_csv_path2 = "Y:"
            csv_path = QFileDialog.getExistingDirectory(self, "Open Directory", default_csv_path2)
            self.ui.csv_path.setText(csv_path)
    
        # def load_draw_csv_start(self):
        #     self.ui.state.setText("drawing start ！！！")

    def load_draw_csv(self):
        self.ui.state.setText("drawing start ！！！")
        QApplication.processEvents()  # 立即更新界面

        if not self.ui.csv_path.toPlainText().strip():
            QMessageBox.information(self, "Warning", "Please enter the CSV path!")
            return
        else:
            self.csv_path = self.ui.csv_path.toPlainText().strip()

        # 拼接文件路径
        csv_name = os.path.join(self.csv_path, self.ID + ".csv")
        df = pd.read_csv(csv_name, index_col=0)

        previous_point = None
        area_ABC = []
        in_lengh = []

        # 遍历csv中的每个坐标点
        for index, row in df.iterrows():
            point = QPointF(row['X'], row['Y'])
            x = row['X']
            y = row['Y']

            # 判断点在哪个区域
            if self.triangle_area_A.contains(point):
                area_ABC.append("area_A")
                color = QColor(255, 0, 0)  # 紫色
                
                in_lengh.append(self.point_to_line_distance(point, self.top_point_A, self.bottom_point_A))

            elif self.triangle_area_B.contains(point):
                area_ABC.append("area_B")
                color = QColor(0, 255, 0)  # 青色
                in_lengh.append(self.point_to_line_distance(point, self.top_point_B, self.bottom_point_B))
                # color code
                # length_tmp = self.point_to_line_distance(point, self.top_point_B, self.bottom_point_B)
                # in_lengh.append(length_tmp)
                # if length_tmp*0.8 >255:
                #     color = QColor(0, 255, 0,255)
                # else:
                #     color = QColor(0, 255, 0,length_tmp*0.8)  # 青色
                # # color = QColor(0, 255, 0)  # 青色


            elif self.triangle_area_C.contains(point):
                area_ABC.append("area_C")
                color = QColor(0, 0, 255)  # 蓝色（可以自定义）
                in_lengh.append(self.point_to_line_distance(point, self.top_point_C, self.bottom_point_C))
            else:
                area_ABC.append("center")
                color = QColor(25, 25, 25)  # 黑灰色
                in_lengh.append(0)

            # 画线
            if previous_point is not None:
                line_item = QGraphicsLineItem(previous_point.x(), previous_point.y(), x, y)
                line_item.setPen(QPen(color, 0.5))
                self.scene.addItem(line_item)

            previous_point = QPointF(x, y)

        # 保存分类后的CSV
        df["location"] = area_ABC
        df["in_lengh"] = in_lengh
        csv_new_path = os.path.join(self.csv_path, self.ID + "_new.csv")
        df.to_csv(csv_new_path)
        self.df = df

        self.ui.state.setText("drawing finish ！！！")

    def point_to_line_distance(self,point, top_point, bottom_point):
        x1, y1 = top_point.x(), top_point.y()
        x2, y2 = bottom_point.x(), bottom_point.y()
        xp, yp = point.x(), point.y()

        numerator = abs((y2 - y1)*xp - (x2 - x1)*yp + x2*y1 - y2*x1)
        denominator = math.hypot(y2 - y1, x2 - x1)  # sqrt((y2 - y1)^2 + (x2 - x1)^2)

        distance1 = numerator / denominator
        distance2 = math.hypot(xp - x2, yp - y2)
        try:
            distance = math.sqrt(distance2**2 - distance1**2)
        except:
            distance = 0
        return distance





    def draw_heatmap(self):
        # 模拟一些数据来创建热图
        self.scene_heatmap.addPixmap(self.pixmap)
        heatmap, xedges, yedges = np.histogram2d(self.df['X'], self.df['Y'], bins=200,range=[[0, self.pixmap.width()], [0, self.pixmap.height()]])
        heatmap = gaussian_filter(heatmap, sigma=5)  # 应用高斯模糊，使得热图更平滑
        # self.pixmap.height()
        extent = [0, self.pixmap.width(), 0, self.pixmap.height()]
        # print(self.pixmap.width())

        # 使用 Matplotlib 绘制热图
        fig, ax = plt.subplots()
        ax.imshow(heatmap.T, extent=extent, origin='upper', cmap='jet', alpha=0.7)
        ax.set_xticks([])  # 移除 x 轴刻度
        ax.set_yticks([])  # 移除 y 轴刻度
        # plt.colorbar(ax.imshow(heatmap.T, extent=extent, origin='lower', cmap='jet', alpha=0.7), shrink=0.6)
        plt.subplots_adjust(left=0, right=1, top=1, bottom=0)
        # 将 matplotlib 图保存为 QPixmap
        buf = BytesIO()
        plt.savefig(buf, format='png')
        plt.close()
        # plt.savefig(r"D:\UI\new.png")
        buf.seek(0)
        qimage = QImage.fromData(buf.getvalue())
        pixmap2 = QPixmap.fromImage(qimage)

        # 将热图添加到 QGraphicsScene 中
        pixmap_item = QGraphicsPixmapItem(pixmap2)
        pixmap_item.setOpacity(0.9)
        self.scene_heatmap.addItem(pixmap_item)


        self.ui.graphicsView.setScene(self.scene_heatmap)

    
    def open_pic_save_path(self):

        if not self.ui.pic_save_path.toPlainText().strip():
            default_pic_path2 = "Y:"
            pic_save_path = QFileDialog.getExistingDirectory(self, "Open Directory", default_pic_path2)
            self.ui.pic_save_path.setText(pic_save_path)

    def open_csv_save_path(self):

        if not self.ui.csv_save_path.toPlainText().strip():
            default_csv_save_path2 = "Y:"
            csv_save_path = QFileDialog.getExistingDirectory(self, "Open Directory", default_csv_save_path2)
            self.ui.csv_save_path.setText(csv_save_path)


    def save_heatmap(self):
        if not self.ui.pic_save_path.toPlainText().strip():
            QMessageBox.warning(self, "Error", "请输入存图路径。")
        else:
            scene = self.ui.graphicsView.scene()
            # 设置分辨率
            dpi = 300
            scale_factor = dpi / 72  # 默认 72 DPI
            width = int(self.ui.graphicsView.width() * scale_factor)
            height = int(self.ui.graphicsView.height() * scale_factor)

            # 创建 QImage 并设置白色背景
            image = QImage(width, height, QImage.Format_ARGB32)
            image.fill(Qt.white)

            # 设置 DPI
            image.setDotsPerMeterX(int(dpi / 0.0254))
            image.setDotsPerMeterY(int(dpi / 0.0254))

            # 用 QPainter 绘制场景内容到 QImage 上
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            scene.render(painter, target=QRectF(0, 0, width, height), source=scene.sceneRect())
            painter.end()
            savepath_tmp = os.path.join(self.ui.pic_save_path.toPlainText().strip(),self.ID+"_heatmap.png")
            image.save(savepath_tmp)
            self.ui.state.setText("Pic of heatmap Exported ！！！")

    def remove_and_record_positions(self,seq,threshold=56,remove_element="center"):
        simplified_seq = []  # 用于存储简化后的区域
        removed_positions = []  # 用于存储被去除区域的位置
        previous = None  # 上一个区域
        count = 0  # 当前区域的重复次数
        start_index = 0  # 当前区域的起始位置

        for i, current in enumerate(seq):
            if current == previous:  # 如果当前区域和上一个区域相同
                count += 1  # 增加计数
            else:
                if previous is not None:  # 如果当前区域不等于上一个区域
                    if count < threshold:  # 如果连续重复次数少于阈值
                        # 记录被去除的位置范围
                        removed_positions.append((previous, start_index, i - 1))
                    else:
                        simplified_seq.append(previous)  # 将当前区域添加到简化序列
                # 更新当前区域和计数
                previous = current
                count = 1  # 当前区域计数为1
                start_index = i  # 更新起始位置为当前索引

        # 处理最后一个区域
        if previous is not None:
            if count < threshold:
                removed_positions.append((previous, start_index, len(seq) - 1))  # 记录被去除的最后一段
            else:
                simplified_seq.append(previous)
        
        simplified_seq_new = [i for i in simplified_seq if i != remove_element]
        removed_positions_new = [item for item in removed_positions if item[0] != remove_element]

        return simplified_seq_new, removed_positions_new
        # return simplified_seq, removed_positions

    

    def plot_data(self):

        # self.scene_data.addPixmap(self.pixmap)
        df_all = self.df
        # 帧率（按需调整）
        self.fps = (len(df_all))/600
        df_all['Time_sec'] = df_all.index/self.fps
        df_all["Dist2Center"] = df_all["in_lengh"]*self.pixel2lenth
        # print(self.fps)
        # df_all.tocsv("D:\tmp\dfall_test.csv")


        entry_sequence = df_all['location'].tolist()
        self.entry_sequence_new,self.remove_positions= self.remove_and_record_positions(entry_sequence,threshold=self.fps*2,remove_element="center")
        # 颜色映射
        color_map = {
            'area_A': 'red',
            'area_B': 'green',
            'area_C': 'blue',
            'center': 'black'
        }

        # 总时间和分段信息
        total_time = df_all['Time_sec'].max()
        segments = 4
        time_per_segment = total_time / segments

        width = self.ui.graphicsView.width()
        height = self.ui.graphicsView.height()

        dpi = 100
        figsize = (width / dpi, height / dpi)


        # 创建子图
        fig, axes = plt.subplots(segments, 1, figsize=figsize, sharey=True)

        # 遍历每个子图段
        for i in range(segments):
            start_time = i * time_per_segment
            end_time = (i + 1) * time_per_segment if i < segments - 1 else total_time

            ax = axes[i]

            # 当前段数据
            df_all_segment = df_all[(df_all['Time_sec'] >= start_time) & (df_all['Time_sec'] < end_time)]

            # 准备线段数据
            points = np.array([df_all_segment['Time_sec'], df_all_segment['Dist2Center']]).T.reshape(-1, 1, 2)
            segments_lines = np.concatenate([points[:-1], points[1:]], axis=1)

            # 每个线段的颜色根据 location 决定（用前一点的 location）
            colors = df_all_segment['location'].map(color_map).iloc[:-1].values

            # 创建线段集合
            lc = LineCollection(segments_lines, colors=colors, linewidths=2)
            ax.add_collection(lc)

            # 在当前段上为 cell7 指定的区域添加阴影
            for area, idx_start, idx_end in self.remove_positions:
                # 若索引超出 df_all 范围，则跳过
                if idx_start >= len(df_all) or idx_end >= len(df_all):
                    continue
                shade_start_time = df_all.loc[idx_start, 'Time_sec']
                shade_end_time = df_all.loc[idx_end, 'Time_sec']
                # 判断该区域是否与当前段有交集
                if shade_start_time < end_time and shade_end_time >= start_time:
                    current_shade_start = max(shade_start_time, start_time)
                    current_shade_end = min(shade_end_time, end_time)
                    # ax.axvspan(current_shade_start, current_shade_end, color=color_map.get(area, 'gray'), alpha=0.5)
                    ax.axvspan(current_shade_start, current_shade_end, color="black", alpha=0.4)

            # 设定 x, y 范围
            ax.set_xlim(start_time, end_time)
            ax.set_ylim(df_all['Dist2Center'].min(), df_all['Dist2Center'].max())

            # 设置 x 轴刻度为每 30s
            ax.set_xticks(np.arange(start_time, end_time, 30))

            # ax.set_title(f'Time {start_time:.1f}s to {end_time:.1f}s')
            ax.set_xlabel(f'Time {start_time:.0f}s to {end_time:.0f}s')
            ax.set_ylabel('Lengh (cm)')
            if i==0:
                ax.set_title(self.ID)
                # ax.set_ylabel('in_lengh (mm)')
            # ax.grid(True)

        # 手动添加 legend
        legend_patches = [mpatches.Patch(color=c, label=l) for l, c in color_map.items()]
        fig.legend(handles=legend_patches, loc='upper right')

        plt.tight_layout(rect=[0, 0, 0.93, 1])
        savepath_tmp = os.path.join(self.ui.pic_save_path.toPlainText().strip(),self.ID+"_region.png")
        plt.savefig(savepath_tmp,dpi=300)

        # plt.subplots_adjust(left=0, right=1, top=1, bottom=0)
        # 将 matplotlib 图保存为 QPixmap
        buf = BytesIO()
        plt.savefig(buf, format='png')
        plt.close()
        # plt.savefig(r"D:\UI\new.png")
        
        qimage = QImage.fromData(buf.getvalue())
        pixmap2 = QPixmap.fromImage(qimage)
        buf.truncate(0) 
        buf.close()

        # 将热图添加到 QGraphicsScene 中
        pixmap_item = QGraphicsPixmapItem(pixmap2)
        pixmap_item.setOpacity(1)
        self.scene_data.addItem(pixmap_item)
        pixmap2 = QPixmap()  # 相当于释放资源



        self.ui.graphicsView.setScene(self.scene_data)



        
        
 
   

        
    def export_data(self):
        self.ui.state.setText("Csv files start ！！！")
        QApplication.processEvents()  # 立即更新界面
        import json
        jsonpath = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_remove.json")
        # print(self.new_points)
        with open(jsonpath, 'w') as f:
            json.dump(self.remove_positions, f)
        jsonpath_seq = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_seq.json")
        # print(self.new_points)
        with open(jsonpath_seq, 'w') as f:
            json.dump(self.entry_sequence_new, f)

        # 计算成功转化次数
        successful_alternations = 0
        total_possible_alternations = len(self.entry_sequence_new) - 2  # 必须有3次进入才算一次

        for i in range(total_possible_alternations):
            current_triplet = self.entry_sequence_new[i:i+3]
            if len(set(current_triplet)) == 3:
                successful_alternations += 1

        # 计算转化率
        if total_possible_alternations > 0:
            alternation_rate = (successful_alternations / total_possible_alternations) * 100
        else:
            alternation_rate = 0

        if not self.ui.csv_save_path.toPlainText().strip():
            QMessageBox.warning(self, "Error", "请输入存图路径。")
        else:
            df_dict = {}
            df_dict['ID'] = self.ID
            df_dict['Alternation Rate'] = alternation_rate
            df_dict['Successful Alternations'] = successful_alternations
            df_dict['Total Possible Alternations'] = total_possible_alternations
            df_dict['area_A_time'] = len(self.df[self.df['location'] == 'area_A'])/self.fps
            df_dict['area_B_time'] = len(self.df[self.df['location'] == 'area_B'])/self.fps
            df_dict['area_C_time'] = len(self.df[self.df['location'] == 'area_C'])/self.fps
            df_data = pd.DataFrame([df_dict])
            csv_save_path = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_data.csv")
            df_data.to_csv(csv_save_path)

        self.ui.state.setText("the SAB is %d ！！！"%alternation_rate)
        # 改变标签的颜色
        

    def save_route(self):
        if not self.ui.pic_path.toPlainText().strip():
            QMessageBox.warning(self, "Error", "请输入存图路径。")
        else:        
            
            if self.triangle_area_C in self.ui.graphicsView.scene().items():
                self.ui.graphicsView.scene().removeItem(self.triangle_area_C)

            if self.triangle_area_B in self.ui.graphicsView.scene().items():
                self.ui.graphicsView.scene().removeItem(self.triangle_area_B)
       
            if self.triangle_area_A in self.ui.graphicsView.scene().items():
                self.ui.graphicsView.scene().removeItem(self.triangle_area_A)

            if self.triangle_height_line_A in self.ui.graphicsView.scene().items():
                self.ui.graphicsView.scene().removeItem(self.triangle_height_line_A)
            if self.triangle_height_line_B in self.ui.graphicsView.scene().items():
                self.ui.graphicsView.scene().removeItem(self.triangle_height_line_B) 
            if self.triangle_height_line_C in self.ui.graphicsView.scene().items():
                self.ui.graphicsView.scene().removeItem(self.triangle_height_line_C)

            scene = self.ui.graphicsView.scene()
            # 设置分辨率
            dpi = 300
            scale_factor = dpi / 72  # 默认 72 DPI
            width = int(self.ui.graphicsView.width() * scale_factor)
            height = int(self.ui.graphicsView.height() * scale_factor)

            # 创建 QImage 并设置白色背景
            image = QImage(width, height, QImage.Format_ARGB32)
            image.fill(Qt.white)

            # 设置 DPI
            image.setDotsPerMeterX(int(dpi / 0.0254))
            image.setDotsPerMeterY(int(dpi / 0.0254))

            # 用 QPainter 绘制场景内容到 QImage 上
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            scene.render(painter, target=QRectF(0, 0, width, height), source=scene.sceneRect())
            painter.end()
            savepath_tmp = os.path.join(self.ui.pic_path.toPlainText().strip(),self.ID+"_route.png")
            image.save(savepath_tmp)
            self.ui.state.setText("Pic of routes Exported ！！！")


if __name__ == "__main__":
    app = QApplication([])
    mainWin = MainWindow()
    mainWin.show()
    sys.exit(app.exec())


