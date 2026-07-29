# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'OFOhLwNM.ui'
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


class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        if not MainWindow.objectName():
            MainWindow.setObjectName(u"MainWindow")
        MainWindow.setEnabled(True)
        MainWindow.resize(1106, 613)
        self.centralwidget = QWidget(MainWindow)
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
        self.Export_csv.setGeometry(QRect(969, 430, 121, 71))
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
        self.novel_area = QPushButton(self.centralwidget)
        self.novel_area.setObjectName(u"novel_area")
        self.novel_area.setGeometry(QRect(830, 240, 120, 40))
        self.novel_area.setFont(font)
        self.novel_area.setIconSize(QSize(40, 16))
        self.social_area = QPushButton(self.centralwidget)
        self.social_area.setObjectName(u"social_area")
        self.social_area.setGeometry(QRect(700, 240, 120, 40))
        self.social_area.setFont(font)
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
        self.old_area.setGeometry(QRect(960, 240, 121, 41))
        self.old_area.setFont(font)
        self.old_area.setIconSize(QSize(40, 16))
        MainWindow.setCentralWidget(self.centralwidget)
        self.menubar = QMenuBar(MainWindow)
        self.menubar.setObjectName(u"menubar")
        self.menubar.setGeometry(QRect(0, 0, 1106, 33))
        MainWindow.setMenuBar(self.menubar)
        self.statusbar = QStatusBar(MainWindow)
        self.statusbar.setObjectName(u"statusbar")
        MainWindow.setStatusBar(self.statusbar)

        self.retranslateUi(MainWindow)

        QMetaObject.connectSlotsByName(MainWindow)
    # setupUi

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(QCoreApplication.translate("MainWindow", u"Three Chamber", None))
        self.Chose_pic.setText(QCoreApplication.translate("MainWindow", u"Chose pic", None))
        self.load_pic.setText(QCoreApplication.translate("MainWindow", u"load pic", None))
        self.draw_line.setText(QCoreApplication.translate("MainWindow", u"draw_bar", None))
        self.comfirm_scale.setText(QCoreApplication.translate("MainWindow", u"comfirm bar", None))
        self.Export_csv.setText(QCoreApplication.translate("MainWindow", u"export csv", None))
        self.draw_route.setText(QCoreApplication.translate("MainWindow", u"draw route", None))
        self.heatmap.setText(QCoreApplication.translate("MainWindow", u"heatmap", None))
        self.load_csv.setText(QCoreApplication.translate("MainWindow", u"Raw csv path", None))
        self.novel_area.setText(QCoreApplication.translate("MainWindow", u"Circle area", None))
        self.social_area.setText(QCoreApplication.translate("MainWindow", u"Triangle area", None))
        self.label.setText(QCoreApplication.translate("MainWindow", u"\u80cc\u666f", None))
        self.label_2.setText(QCoreApplication.translate("MainWindow", u"\u77eb\u6b63", None))
        self.label_3.setText(QCoreApplication.translate("MainWindow", u"\u6570\u636e\u5206\u6790", None))
        self.label_4.setText(QCoreApplication.translate("MainWindow", u"\u753b\u533a\u57df", None))
        self.label_5.setText(QCoreApplication.translate("MainWindow", u"\u5b9e\u9a8c\u603b\u65f6\u95f4", None))
        self.pic_save_but.setText(QCoreApplication.translate("MainWindow", u"Pic save path", None))
        self.csv_save_but.setText(QCoreApplication.translate("MainWindow", u"Csv save path", None))
        self.draw_route_save.setText(QCoreApplication.translate("MainWindow", u"export route", None))
        self.heatmap_save.setText(QCoreApplication.translate("MainWindow", u"export map", None))
        self.state.setText(QCoreApplication.translate("MainWindow", u"states", None))
        self.old_area.setText(QCoreApplication.translate("MainWindow", u"Old area", None))
    # retranslateUi

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        # 创建Ui_MainWindow的实例
        self.ui = Ui_MainWindow()
        # 设置UI
        self.ui.setupUi(self)

        # 初始化图形场景
        self.scene = QGraphicsScene(self)
        self.scene_heatmap = QGraphicsScene(self)
        self.ui.graphicsView.setScene(self.scene)

        # 初始化图片文件路径
        self.imgfile = None

        self.start_point = None
        self.line_item = None
        self.drawing = False  # 标记当前是否处于绘制状态

        self.social_points = []  # 存储四个点
        self.novel_points = [] 
        self.ellipse_social_item = None
        self.ellipse_social_item_big = None
        # self.ellipse_novel_item = None

        self.point_A  = None
        self.point_B = None
        self.point_C = None

        self.ellipse_novel_item = None
        self.ellipse_novel_item_big = None

        self.drawing_social_circle_state = False
        self.drawing_novel_circle_state = False
        # 假设 self.ui.graphicsView 和 scene 已经初始化
        # self.ui.graphicsView.setScene(self.scene)
        
        # 连接按钮，用于开始绘制矩形
        # self.ui.draw_route.clicked.connect(self.load_draw_csv_start)
        # self.ui.Export_csv.clicked.connect(self.export_data_start)

        self.ui.social_area.clicked.connect(self.drawing_social_circle)
        self.ui.novel_area.clicked.connect(self.drawing_novel_circle) 
        self.ui.Chose_pic.clicked.connect(self.browse_image)
        self.ui.load_pic.clicked.connect(self.load_image)
        self.ui.draw_line.clicked.connect(self.start_drawing)
        self.ui.comfirm_scale.clicked.connect(self.calculate_line_length)
        self.ui.load_csv.clicked.connect(self.open_csv_path)
        self.ui.draw_route.clicked.connect(self.load_draw_csv)
        self.ui.heatmap.clicked.connect(self.draw_heatmap)
        self.ui.Export_csv.clicked.connect(self.export_data)
        self.ui.heatmap_save.clicked.connect(self.save_heatmap)
        self.ui.draw_route_save.clicked.connect(self.save_route)
        self.ui.pic_save_but.clicked.connect(self.open_pic_save_path)
        self.ui.csv_save_but.clicked.connect(self.open_csv_save_path)
        self.ui.state.setStyleSheet("color: red;")
        self.ui.old_area.clicked.connect(self.load_old_area)
        self.ui.total_time.setPlainText("10")
        self.ui.scale.setPlainText("40")

        # self.ui.draw_route.clicked.connect(self.load_draw_csv_start)
    
        # 将自定义的鼠标点击事件处理器绑定到 graphicsView
        

    def browse_image(self):
        # Open file dialog to select an image
        if not self.ui.pic_path.toPlainText().strip():
            default_path = "D:\\UI"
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
                if self.ellipse_social_item is not None:
                    self.scene.removeItem(self.ellipse_social_item)
                if self.ellipse_novel_item is not None:   
                    self.scene.removeItem(self.ellipse_novel_item)

                if self.ellipse_social_item_big is not None:
                    self.scene.removeItem(self.ellipse_social_item_big)
                if self.ellipse_novel_item_big is not None:   
                    self.scene.removeItem(self.ellipse_novel_item_big)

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



    def drawing_social_circle(self):
   
        if self.ellipse_social_item in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.ellipse_social_item)  # 从场景中移除线段
            self.ellipse_social_item = None
        if self.ellipse_social_item_big in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.ellipse_social_item_big)  # 从场景中移除线段
            self.ellipse_social_item_big = None
 
        # 启用绘制模式
        self.ui.social_area.setStyleSheet("color: red;")
        self.drawing_social_circle_state = True
        self.social_points.clear()  # 清空之前的点
        self.ui.graphicsView.setCursor(Qt.CrossCursor)

        # 绑定鼠标点击事件
        self.ui.graphicsView.mousePressEvent = self.Social_handle_mouse_click

    def Social_handle_mouse_click(self, event):
        # 检查是否启用绘制模式
        if self.drawing_social_circle_state:
            # 将点击位置转换为场景坐标
            scene_pos = self.ui.graphicsView.mapToScene(event.position().toPoint())
            if event.button() == Qt.LeftButton:
                if self.point_A is None:
                    self.point_A = scene_pos
                elif self.point_B is None:
                    self.point_B = scene_pos
                else:

                    self.point_C = scene_pos
                    # self.create_ellipse()
                    # self.draw_social_circle()
                    self.draw_social_circle()

                    self.ui.graphicsView.setCursor(Qt.ArrowCursor)  # 恢复光标
                    # 解除鼠标事件绑定
                    self.ui.graphicsView.mousePressEvent = None
                
    def find_circumcircle_center(self, point_A, point_B, point_C):
        # 提取三个点坐标
        A = point_A
        B = point_B
        C = point_C
        
 
        def get_perpendicular_bisector(p1, p2):
            # 获取QPointF的坐标值
            x1, y1 = p1.x(), p1.y()
            x2, y2 = p2.x(), p2.y()
            
            # 计算中点（可保留为元组或改用QPointF）
            mid_x = (x1 + x2) / 2
            mid_y = (y1 + y2) / 2
            mid_point = (mid_x, mid_y)  # 或者 QPointF(mid_x, mid_y)
            
            # 处理垂直边（x坐标相同）
            if x1 == x2:
                return (None, mid_y)  # 垂直平分线为水平线 y=mid_y
            
            # 处理水平边（y坐标相同）
            if y1 == y2:
                return (mid_x, None)  # 垂直平分线为垂直线 x=mid_x
            
            # 计算原边斜率和垂直平分线斜率
            slope = (y2 - y1) / (x2 - x1)
            perp_slope = -1 / slope
            
            # 返回斜率和截距 (y = kx + b)
            b = mid_y - perp_slope * mid_x
            return (perp_slope, b)
        
        # 获取两条垂直平分线
        line_AB = get_perpendicular_bisector(A, B)
        line_AC = get_perpendicular_bisector(A, C)
        
        # 解联立方程求交点
        try:
            # Case 1: 两条都是普通斜线
            if line_AB[0] is not None and line_AC[0] is not None:
                k1, b1 = line_AB
                k2, b2 = line_AC
                x = (b2 - b1) / (k1 - k2)
                y = k1 * x + b1
                
            # Case 2: AB是垂直线，AC是普通线
            elif line_AB[0] is None:
                x_const = line_AB[1]
                k2, b2 = line_AC
                x = x_const
                y = k2 * x + b2
                
            # Case 3: AC是垂直线，AB是普通线
            elif line_AC[0] is None:
                x_const = line_AC[1]
                k1, b1 = line_AB
                x = x_const
                y = k1 * x + b1
                

        

            center = QPointF(round(x, 10), round(y, 10))
        
            # 计算半径（取圆心到第一个点的距离）
            dx = A.x() - center.x()
            dy = A.y() - center.y()
            radius = math.sqrt(dx**2 + dy**2)
            return (center,radius)  # 消除浮点误差
            
        except ZeroDivisionError:
            raise ValueError("三点共线，无法形成外接圆")
        
    


    def draw_social_circle(self):
        if self.point_A and self.point_B and self.point_C:
            # 计算圆形的中心和半径
            center,radius = self.find_circumcircle_center(self.point_A, self.point_B, self.point_C)

            # center = (self.start_point + self.end_point) / 2
            # radius = (self.start_point - self.end_point).manhattanLength() / 2
            self.social_ellipse_rect = QRectF(center - QPointF(radius, radius), QSizeF(2 * radius, 2 * radius))

            # 绘制圆形
            self.ellipse_social_item = QGraphicsEllipseItem(self.social_ellipse_rect)
            # self.ellipse_item.setBrush(QColor(0, 255, 0, 100))  # 设置填充颜色
            pen = QPen()  # 创建 QPen 对象
            pen.setWidth(1)  # 设置边框宽度
            self.ellipse_social_item.setPen(QColor(20, 20, 20))  # 设置边框颜色

            self.scene.addItem(self.ellipse_social_item)
            self.ui.social_area.setStyleSheet("color: black;")

            bigpixel = 8/self.pixel2lenth
            # center = (self.start_point + self.end_point) / 2
            radius_big_horizontal = bigpixel
            radius_big_vertical = bigpixel

            # radius = (self.start_point - self.end_point).manhattanLength() / 2
            self.social_ellipse_rect_big = QRectF(center - QPointF(radius_big_horizontal, radius_big_vertical),
                                                   QSizeF(2 * radius_big_horizontal, 2 * radius_big_vertical))

            # 绘制圆形
            self.ellipse_social_item_big = QGraphicsEllipseItem(self.social_ellipse_rect_big)
            # self.ellipse_item.setBrush(QColor(0, 255, 0, 100))  # 设置填充颜色
            pen = QPen()  # 创建 QPen 对象
            pen.setWidth(4)  # 设置边框宽度
            self.ellipse_social_item_big.setPen(QColor(200, 0, 200))  # 设置边框颜色
            self.scene.addItem(self.ellipse_social_item_big)
            self.ui.social_area.setStyleSheet("color: black;")
            
            # self.social_points = [{"x": p.x(), "y": p.y()} for p in self.start_point]+[{"x": p.x(), "y": p.y()} for p in self.end_point]
            self.point_A  = None
            self.point_B = None
            self.point_C = None
       

    def drawing_novel_circle(self):
   
        if self.ellipse_novel_item in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.ellipse_novel_item)  # 从场景中移除线段
            self.ellipse_novel_item = None
        if self.ellipse_novel_item_big in self.ui.graphicsView.scene().items():
            self.ui.graphicsView.scene().removeItem(self.ellipse_novel_item_big)  # 从场景中移除线段
            self.ellipse_novel_item_big = None
 
        # 启用绘制模式
        self.ui.novel_area.setStyleSheet("color: red;")
        self.drawing_novel_circle_state = True
        self.novel_points.clear()  # 清空之前的点
        self.ui.graphicsView.setCursor(Qt.CrossCursor)

        # 绑定鼠标点击事件
        self.ui.graphicsView.mousePressEvent = self.novel_handle_mouse_click

    def novel_handle_mouse_click(self, event):
        # 检查是否启用绘制模式
        if self.drawing_novel_circle_state:
            # 将点击位置转换为场景坐标
            scene_pos = self.ui.graphicsView.mapToScene(event.position().toPoint())
            if event.button() == Qt.LeftButton:
                if self.start_point is None:
                    self.start_point = scene_pos
                else:
                    self.end_point = scene_pos
                    # self.create_ellipse()
                    # self.draw_novel_circle()
                    self.draw_novel_circle()

                    self.ui.graphicsView.setCursor(Qt.ArrowCursor)  # 恢复光标
                    # 解除鼠标事件绑定
                    self.ui.graphicsView.mousePressEvent = None
                

    def draw_novel_circle(self):
        if self.start_point and self.end_point:
            # 计算圆形的中心和半径
            center = (self.start_point + self.end_point) / 2
            radius = (self.start_point - self.end_point).manhattanLength() / 2
            self.novel_ellipse_rect = QRectF(center - QPointF(radius, radius), QSizeF(2 * radius, 2 * radius))

            # 绘制圆形
            self.ellipse_novel_item = QGraphicsEllipseItem(self.novel_ellipse_rect)
            # self.ellipse_item.setBrush(QColor(0, 255, 0, 100))  # 设置填充颜色
            pen = QPen()  # 创建 QPen 对象
            pen.setWidth(1)  # 设置边框宽度
            self.ellipse_novel_item.setPen(QColor(20, 20, 20))  # 设置边框颜色

            self.scene.addItem(self.ellipse_novel_item)
            self.ui.novel_area.setStyleSheet("color: black;")

            bigpixel = 8/self.pixel2lenth
            center = (self.start_point + self.end_point) / 2
            radius_big_horizontal = bigpixel
            radius_big_vertical = bigpixel

            # radius = (self.start_point - self.end_point).manhattanLength() / 2
            self.novel_ellipse_rect_big = QRectF(center - QPointF(radius_big_horizontal, radius_big_vertical),
                                                  QSizeF(2 * radius_big_horizontal, 2 * radius_big_vertical))

            # 绘制圆形
            self.ellipse_novel_item_big = QGraphicsEllipseItem(self.novel_ellipse_rect_big)
            # self.ellipse_item.setBrush(QColor(0, 255, 0, 100))  # 设置填充颜色
            pen = QPen()  # 创建 QPen 对象
            pen.setWidth(4)  # 设置边框宽度
            self.ellipse_novel_item_big.setPen(QColor(0, 200, 200))  # 设置边框颜色
            self.scene.addItem(self.ellipse_novel_item_big)
            self.ui.novel_area.setStyleSheet("color: black;")
            # self.novel_points = [{"x": p.x(), "y": p.y()} for p in self.start_point]+[{"x": p.x(), "y": p.y()} for p in self.end_point]
            self.start_point = None
            self.end_point = None        

       
    def load_old_area(self):
        self.scene.addItem(self.ellipse_social_item)
        self.scene.addItem(self.ellipse_novel_item)
        self.scene.addItem(self.ellipse_social_item_big)
        self.scene.addItem(self.ellipse_novel_item_big)
    
    def open_csv_path(self):

        if not self.ui.csv_path.toPlainText().strip():
            default_csv_path2 = "D:\\UI"
            csv_path = QFileDialog.getExistingDirectory(self, "Open Directory", default_csv_path2)
            self.ui.csv_path.setText(csv_path)
    
    # def load_draw_csv_start(self):
    #     self.ui.state.setText("drawing start ！！！")

    def load_draw_csv(self):
        self.ui.state.setText("drawing start ！！！")
        QApplication.processEvents()  # 立即更新界面
        if not self.ui.csv_path.toPlainText().strip():
            QMessageBox.information("please enter the line length")
        else:

            self.csv_path = self.ui.csv_path.toPlainText().strip()
        
        # self.ui.state.setText("Drawing routes……")
        csv_name = os.path.join(self.csv_path,self.ID+".csv")
        df = pd.read_csv(csv_name,index_col=0)
        social_or_novel = []

        path_circle = QPainterPath()
        path_triangle = QPainterPath()
        path_center = QPainterPath()
        circle_started = False
        triangle_started = False
        center_started = False

        for index, row in df.iterrows():
            point = QPointF(row['X'], row['Y'])
            x = row['X']
            y = row['Y']

            if self.ellipse_novel_item_big.contains(point):
                social_or_novel.append("circle")
                if not circle_started: path_circle.moveTo(x, y); circle_started = True
                else: path_circle.lineTo(x, y)
            elif self.ellipse_social_item_big.contains(point):
                social_or_novel.append("triangle")
                if not triangle_started: path_triangle.moveTo(x, y); triangle_started = True
                else: path_triangle.lineTo(x, y)
            else:
                social_or_novel.append("center")
                if not center_started: path_center.moveTo(x, y); center_started = True
                else: path_center.lineTo(x, y)

        circle_item = QGraphicsPathItem(path_circle)
        circle_item.setPen(QPen(QColor(0, 200, 200), 0.5))
        self.scene.addItem(circle_item)
        triangle_item = QGraphicsPathItem(path_triangle)
        triangle_item.setPen(QPen(QColor(200, 0, 200), 0.5))
        self.scene.addItem(triangle_item)
        center_item = QGraphicsPathItem(path_center)
        center_item.setPen(QPen(QColor(25, 25, 25), 0.5))
        self.scene.addItem(center_item)
        # self.ui.draw_route.setStyleSheet("color: black;")
        df["location"] = social_or_novel
        csv_new_path = os.path.join(self.csv_path,self.ID+"_new.csv")
        # print(csv_new_path)
        df.to_csv(csv_new_path)
        self.df = df
        self.ui.state.setText("drawing finish ！！！")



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

        self.white_ellipse_social_item = QGraphicsEllipseItem(self.social_ellipse_rect_big)
        white_pen = QPen(QColor(255, 255, 255))  # 创建白色色边框
        white_pen.setWidth(2.5)  # 设置边框宽度
        white_pen.setStyle(Qt.DashLine)
        self.white_ellipse_social_item.setPen(white_pen)  # 设置边框颜色
        self.scene_heatmap.addItem(self.white_ellipse_social_item)


        self.white_ellipse_novel_item = QGraphicsEllipseItem(self.novel_ellipse_rect_big)
        # white_pen = QPen(QColor(255, 255, 255))  # 创建白色色边框
        # white_pen.setWidth(2.5)  # 设置边框宽度
        self.white_ellipse_novel_item.setPen(white_pen)  # 设置边框颜色
        self.scene_heatmap.addItem(self.white_ellipse_novel_item)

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
        
    def export_data(self):
        self.ui.state.setText("Csv files start ！！！")
        QApplication.processEvents()  # 立即更新界面
        all_dist = []
        self.df = self.df.reset_index()
        for index, row in self.df.iterrows(): 
            if index !=0:
                # print(index)
                x0 = self.df.iloc[index-1,:]["X"]
                y0 = self.df.iloc[index-1,:]["Y"]
                x = row['X']
                y = row['Y']
                dist = ((x-x0)**2+(y-y0)**2)**0.5
                all_dist.append(dist)
        df_all = self.df.drop(index=0)
        df_all["pixel_dist"] = all_dist
        pixel2lenth = self.pixel2lenth
        df_all["actual_dist"] = df_all["pixel_dist"]*pixel2lenth
        time = 60*int(self.ui.total_time.toPlainText())
        freq = len(df_all)/time
        df_all["velocity"] = df_all["actual_dist"]*freq

        s1 = df_all.groupby('location')['velocity'].mean()
        s2 = df_all.groupby('location')['actual_dist'].sum()
        s3 =  df_all.groupby('location').size()/freq
        s3.name="time"
        s4 = df_all[df_all['velocity'] == 0].groupby('location').size()/freq
        s4.name="immobility time"
        dfdata_sep = pd.concat([s1,s2,s3,s4],axis=1)
        dfdata_sep["file"] = self.ID

        df_dict = {}
        df_dict["file"] = self.ID
        df_dict["total_dist"] = df_all["actual_dist"].sum()
        df_dict["velocity"] = df_all["velocity"].mean()
        df_dict["immobility time"] = len(df_all[df_all['velocity'] == 0])/freq
        df_dict["triangle_time"] = dfdata_sep.loc["triangle","time"]
        df_dict["circle_time"] = dfdata_sep.loc["circle","time"]
        dfdata_all = pd.DataFrame([df_dict])
        if not self.ui.csv_save_path.toPlainText().strip():
            QMessageBox.warning(self, "Error", "请输入存图路径。")
        else:
            sep_path = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_sep.csv")
            all_path = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_all.csv")
            dfdata_sep.to_csv(sep_path)
            dfdata_all.to_csv(all_path)

        import json
        jsonpath_small = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_circle_points.json")
        # print(self.new_points)
        # 获取矩形的四个顶点并存储在列表中
        top_left = self.social_ellipse_rect_big.topLeft()
        top_right = self.social_ellipse_rect_big.topRight()
        bottom_left = self.social_ellipse_rect_big.bottomLeft()
        bottom_right = self.social_ellipse_rect_big.bottomRight()

        # 将顶点存储在列表中
        social_points =  [{'x_top_left': top_left.x(), 'y_top_left': top_left.y()},
                {'x_top_right': top_right.x(), 'y_top_right': top_right.y()},
                {'x_bottom_left': bottom_left.x(), 'y_bottom_left': bottom_left.y()},
                {'x_bottom_right': bottom_right.x(), 'y_bottom_right': bottom_right.y()}
            ]
        with open(jsonpath_small, 'w') as f:
            json.dump(social_points, f)

        jsonpath_big = os.path.join(self.ui.csv_save_path.toPlainText().strip(),self.ID+"_triangle_points.json")        
        
        top_left = self.novel_ellipse_rect_big.topLeft()
        top_right = self.novel_ellipse_rect_big.topRight()
        bottom_left = self.novel_ellipse_rect_big.bottomLeft()
        bottom_right = self.novel_ellipse_rect_big.bottomRight()

        # 将顶点存储在列表中
        novel_points = [{'x_top_left': top_left.x(), 'y_top_left': top_left.y()},
                {'x_top_right': top_right.x(), 'y_top_right': top_right.y()},
                {'x_bottom_left': bottom_left.x(), 'y_bottom_left': bottom_left.y()},
                {'x_bottom_right': bottom_right.x(), 'y_bottom_right': bottom_right.y()}
            ]
        with open(jsonpath_big, 'w') as f:
            json.dump(novel_points, f)
            # json.dump(self.new_points,f)

        self.ui.state.setText("Csv files Exported ！！！")
        # 改变标签的颜色
        

    def save_route(self):
        if not self.ui.pic_path.toPlainText().strip():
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
            savepath_tmp = os.path.join(self.ui.pic_path.toPlainText().strip(),self.ID+"_route.png")
            image.save(savepath_tmp)
            self.ui.state.setText("Pic of routes Exported ！！！")


if __name__ == "__main__":
    app = QApplication([])
    mainWin = MainWindow()
    mainWin.show()
    sys.exit(app.exec())


